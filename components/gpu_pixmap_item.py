import math
import numpy as np
from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QImage, QMatrix4x4, QPixmap, QVector2D, QPainterPath
from PyQt6.QtWidgets import QGraphicsPixmapItem
from PyQt6.QtOpenGLWidgets import QOpenGLWidget
from PyQt6.QtOpenGL import QOpenGLShaderProgram, QOpenGLShader, QOpenGLTexture, QOpenGLFunctions_2_1

class GPUPixmapItem(QGraphicsPixmapItem):
    """
    A GraphicsItem that draws a pixmap using an OpenGL shader for 
    real-time image adjustments (Brightness, Contrast, Gamma, Saturation).
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.shader = None
        self.gpu_enabled = False
        self.current_image = QImage()
        
        # Image adjustment parameters
        self.brightness = 0.0    # -1.0 to 1.0
        self.contrast = 1.0      # 0.0 to 2.0
        self.gamma = 1.0         # 0.1 to 3.0
        self.saturation = 1.0    # 0.0 to 2.0
        self.hue = 0.0           # -180.0 to 180.0
        self.temperature = 0.0   # -100.0 to 100.0
        self.exposure = 1.0      # 0.1 to 3.0
        self.invert = 0.0        # 0.0 or 1.0
        self.sharpen = 0.0       # 0.0 to 100.0
        self.blur = 0.0          # 0.0 to 100.0
        
        self.texture = None
        self._last_pixmap_id = None
        self._new_image_loaded = False
        self._fallback_pixmap_dirty = False

        # Cached OpenGL & Geometry state
        self._gl = None
        self._v_loc = -1
        self._t_loc = -1
        self._last_vertex_wh = (-1.0, -1.0)
        self._cached_vertices = None
        self._cached_tex_coords = np.array([0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0, 1.0], dtype=np.float32).reshape(-1, 2)

    def __del__(self):
        try:
            if self.texture:
                self.texture.destroy()
        except Exception:
            pass

    def boundingRect(self):
        if not self.current_image.isNull():
            return QRectF(0.0, 0.0, float(self.current_image.width()), float(self.current_image.height()))
        return super().boundingRect()

    def shape(self):
        if not self.current_image.isNull():
            path = QPainterPath()
            path.addRect(self.boundingRect())
            return path
        return super().shape()

    def contains(self, point):
        if not self.current_image.isNull():
            return self.boundingRect().contains(point)
        return super().contains(point)

    def hasFrame(self) -> bool:
        return not self.current_image.isNull() or not super().pixmap().isNull()

    def frameSize(self):
        if not self.current_image.isNull():
            return self.current_image.size()
        return super().pixmap().size()

    def pixmap(self) -> QPixmap:
        if self._fallback_pixmap_dirty and not self.current_image.isNull():
            super().setPixmap(QPixmap.fromImage(self.current_image))
            self._fallback_pixmap_dirty = False
        return super().pixmap()

    def setImage(self, image):
        if not image.isNull():
            old_w = self.current_image.width() if not self.current_image.isNull() else 0
            old_h = self.current_image.height() if not self.current_image.isNull() else 0
            rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
            if rgba.width() != old_w or rgba.height() != old_h:
                self.prepareGeometryChange()
            self.current_image = rgba
            if self.gpu_enabled:
                # Defer QPixmap conversion unless pixmap() is explicitly requested;
                # prepareGeometryChange() + shape() keep QGraphicsScene's BSP index accurate.
                self._fallback_pixmap_dirty = True
            else:
                super().setPixmap(QPixmap.fromImage(self.current_image))
                self._fallback_pixmap_dirty = False
            self._new_image_loaded = True
            self.update()
        else:
            if not self.current_image.isNull():
                self.prepareGeometryChange()
            self.current_image = QImage()
            self._fallback_pixmap_dirty = False
            super().setPixmap(QPixmap())
            self._new_image_loaded = False
            self.update()

    def setPixmap(self, pixmap):
        super().setPixmap(pixmap)
        self._fallback_pixmap_dirty = False
        if not pixmap.isNull():
            self.current_image = pixmap.toImage().convertToFormat(QImage.Format.Format_RGBA8888)
            self._new_image_loaded = True
        else:
            self.current_image = QImage()
            self._new_image_loaded = False
        self.update()

    def update_params(self, b, c, g, s, hue=0.0, temp=0.0, exposure=1.0, invert=0.0, sharpen=0.0, blur=0.0):
        self.brightness = b / 100.0
        self.contrast = c
        self.gamma = g
        self.saturation = s
        self.hue = hue
        self.temperature = temp
        self.exposure = exposure
        self.invert = invert
        self.sharpen = sharpen
        self.blur = blur
        self.update()

    def _init_shader(self):
        if self.shader is not None:
            return
            
        self.shader = QOpenGLShaderProgram()
        
        v_shader = """#version 120
        attribute vec4 vertex;
        attribute vec2 texCoord;
        uniform mat4 matrix;
        varying vec2 v_texCoord;
        void main(void) {
            gl_Position = matrix * vertex;
            v_texCoord = texCoord;
        }
        """
        
        f_shader = """#version 120
        varying vec2 v_texCoord;
        uniform sampler2D u_texture;
        uniform float u_opacity;
        
        uniform float u_brightness;
        uniform float u_contrast;
        uniform float u_gamma;
        uniform float u_saturation;
        
        uniform float u_hue;
        uniform float u_temp;
        uniform float u_exposure;
        uniform float u_invert;
        uniform float u_sharpen;
        uniform float u_blur;
        uniform vec2 u_texelSize;
        
        void main(void) {
            vec4 color = texture2D(u_texture, v_texCoord);
            vec3 rgb = color.rgb;
            
            // 0. Blur & Sharpen kernels
            if (u_blur > 0.0 || u_sharpen > 0.0) {
                vec3 center = rgb;
                vec3 top = texture2D(u_texture, v_texCoord + vec2(0.0, u_texelSize.y)).rgb;
                vec3 bottom = texture2D(u_texture, v_texCoord - vec2(0.0, u_texelSize.y)).rgb;
                vec3 left = texture2D(u_texture, v_texCoord - vec2(u_texelSize.x, 0.0)).rgb;
                vec3 right = texture2D(u_texture, v_texCoord + vec2(u_texelSize.x, 0.0)).rgb;
                
                if (u_blur > 0.0) {
                    vec3 blurred = (center * 4.0 + top + bottom + left + right) / 8.0;
                    rgb = mix(rgb, blurred, u_blur);
                }
                if (u_sharpen > 0.0) {
                    vec3 sharpened = center * 5.0 - (top + bottom + left + right);
                    rgb = mix(rgb, sharpened, u_sharpen);
                }
            }
            
            // 1. Exposure
            if (u_exposure != 1.0) {
                rgb = rgb * u_exposure;
            }
            
            // 2. Brightness & Contrast
            rgb = (rgb - 0.5) * u_contrast + 0.5 + u_brightness;
            
            // 3. Gamma
            if (u_gamma != 1.0 && u_gamma > 0.0) {
                rgb = pow(max(rgb, vec3(0.0)), vec3(1.0 / u_gamma));
            }
            
            // 4. Saturation
            if (u_saturation != 1.0) {
                float gray = dot(rgb, vec3(0.299, 0.587, 0.114));
                rgb = mix(vec3(gray), rgb, u_saturation);
            }
            
            // 5. Hue Rotation (Rodrigues' rotation formula)
            if (u_hue != 0.0) {
                vec3 k = vec3(0.57735, 0.57735, 0.57735);
                float cosAngle = cos(u_hue);
                rgb = rgb * cosAngle + cross(k, rgb) * sin(u_hue) + k * dot(k, rgb) * (1.0 - cosAngle);
            }
            
            // 6. Color Temperature
            if (u_temp != 0.0) {
                rgb.r = rgb.r + u_temp * 0.15;
                rgb.b = rgb.b - u_temp * 0.15;
                rgb.g = rgb.g + u_temp * 0.05;
            }
            
            // 7. Invert / Negative
            if (u_invert > 0.5) {
                rgb = vec3(1.0) - rgb;
            }
            
            gl_FragColor = vec4(rgb, color.a * u_opacity);
        }
        """
        
        if not self.shader.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, v_shader):
            print("Vertex shader error:", self.shader.log())
        if not self.shader.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, f_shader):
            print("Fragment shader error:", self.shader.log())
            
        if not self.shader.link():
            print("Shader link error:", self.shader.log())
        else:
            self._v_loc = self.shader.attributeLocation("vertex")
            self._t_loc = self.shader.attributeLocation("texCoord")
 
    def _paint_fallback(self, painter, option, widget):
        if not self.current_image.isNull():
            painter.drawImage(
                QRectF(0.0, 0.0, float(self.current_image.width()), float(self.current_image.height())),
                self.current_image,
            )
        else:
            super().paint(painter, option, widget)

    def paint(self, painter, option, widget):
        native_painting_active = False
        try:
            if not self.gpu_enabled or self.current_image.isNull():
                self._paint_fallback(painter, option, widget)
                return

            # Ensure we are rendering in an OpenGL context
            if not isinstance(widget, QOpenGLWidget):
                self._paint_fallback(painter, option, widget)
                return

            self._init_shader()
            
            if not self.shader or not self.shader.isLinked():
                self._paint_fallback(painter, option, widget)
                return

            img = self.current_image
            
            # Update texture if image dimensions changed
            texture_recreated = False
            if self.texture is None or self.texture.width() != img.width() or self.texture.height() != img.height():
                if self.texture:
                    self.texture.destroy()
                self.texture = QOpenGLTexture(QOpenGLTexture.Target.Target2D)
                self.texture.setSize(img.width(), img.height())
                self.texture.setFormat(QOpenGLTexture.TextureFormat.RGBA8_UNorm)
                self.texture.allocateStorage()
                self.texture.setMinificationFilter(QOpenGLTexture.Filter.Linear)
                self.texture.setMagnificationFilter(QOpenGLTexture.Filter.Linear)
                self.texture.setWrapMode(QOpenGLTexture.WrapMode.ClampToEdge)
                texture_recreated = True
            
            if self._new_image_loaded or texture_recreated:
                # Optimized update: upload CPU image memory directly to GPU texture (no readback!)
                self.texture.setData(QOpenGLTexture.PixelFormat.RGBA, QOpenGLTexture.PixelType.UInt8, img.constBits())
                self._new_image_loaded = False

            painter.beginNativePainting()
            native_painting_active = True
            
            self.shader.bind()
            
            # Attribute locations
            v_loc = self._v_loc if self._v_loc != -1 else self.shader.attributeLocation("vertex")
            t_loc = self._t_loc if self._t_loc != -1 else self.shader.attributeLocation("texCoord")
            
            # Setup Projection Matrix:
            # Use worldTransform (logical widget coordinates) rather than combinedTransform
            # (which includes deviceTransform's HiDPI scale factor), paired with logical
            # widget dimensions in ortho() and physical pixel dimensions in glViewport().
            matrix = QMatrix4x4(painter.worldTransform())
            
            proj = QMatrix4x4()
            proj.ortho(0, widget.width(), widget.height(), 0, -1, 1)
            
            self.shader.setUniformValue("matrix", proj * matrix)
            self.shader.setUniformValue("u_brightness", self.brightness)
            self.shader.setUniformValue("u_contrast", self.contrast)
            self.shader.setUniformValue("u_gamma", self.gamma)
            self.shader.setUniformValue("u_saturation", self.saturation)
            self.shader.setUniformValue("u_hue", float(self.hue * math.pi / 180.0))
            self.shader.setUniformValue("u_temp", float(self.temperature / 100.0))
            self.shader.setUniformValue("u_exposure", float(self.exposure))
            self.shader.setUniformValue("u_invert", float(self.invert))
            self.shader.setUniformValue("u_sharpen", float(self.sharpen / 100.0))
            self.shader.setUniformValue("u_blur", float(self.blur / 100.0))
            self.shader.setUniformValue("u_texelSize", QVector2D(1.0 / max(1, img.width()), 1.0 / max(1, img.height())))
            self.shader.setUniformValue("u_opacity", painter.opacity())
            self.shader.setUniformValue("u_texture", 0)

            self.texture.bind(0)
            
            # Draw Quad
            w = float(img.width())
            h = float(img.height())
            
            if self._last_vertex_wh != (w, h) or self._cached_vertices is None:
                self._cached_vertices = np.array([0.0, 0.0, w, 0.0, w, h, 0.0, h], dtype=np.float32).reshape(-1, 2)
                self._last_vertex_wh = (w, h)

            if self._gl is None:
                self._gl = QOpenGLFunctions_2_1()
                self._gl.initializeOpenGLFunctions()
            
            # Ensure viewport accounts for HiDPI physical pixel ratio
            dpr = widget.devicePixelRatioF() if hasattr(widget, 'devicePixelRatioF') else 1.0
            self._gl.glViewport(0, 0, int(round(widget.width() * dpr)), int(round(widget.height() * dpr)))
            
            self.shader.enableAttributeArray(v_loc)
            self.shader.enableAttributeArray(t_loc)
            
            # Use 2-argument call, shape will define the tuple size
            self.shader.setAttributeArray(v_loc, self._cached_vertices)
            self.shader.setAttributeArray(t_loc, self._cached_tex_coords)
            
            self._gl.glDrawArrays(0x0006, 0, 4) # GL_TRIANGLE_FAN is 0x0006
            
            self.shader.disableAttributeArray(v_loc)
            self.shader.disableAttributeArray(t_loc)
            
            self.shader.release()
            self.texture.release()
            
            painter.endNativePainting()
            native_painting_active = False
            
        except Exception as e:
            if native_painting_active:
                try:
                    painter.endNativePainting()
                except Exception:
                    pass
            # Fallback to standard painting on error
            print(f"Shader paint error: {e}")
            self._paint_fallback(painter, option, widget)
