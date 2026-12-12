from PyQt6.QtCore import Qt, QPoint, QTimer
from PyQt6.QtWidgets import QMenu
from styles import MENU_STYLE
from translations import tr

class PlaylistMenuMixin:
    def show_add_menu(self):
        
        menu_hint = self.addMenu.sizeHint()
        
        pos = self.btn_add.mapToGlobal(QPoint(0, -menu_hint.height()))
        
        self.addMenu.exec(pos)

    def show_sort_menu(self):
        
        if self.playlistList.count() == 0:
            return
        
        menu_hint = self.sortMenu.sizeHint()
        
        pos = self.btn_sort.mapToGlobal(QPoint(0, -menu_hint.height()))
        
        self.sortMenu.exec(pos)

    def show_clear_menu(self):
        
        if self.playlistList.count() == 0:
            return
        
        menu_hint = self.removeMenu.sizeHint()
        
        pos = self.btn_clear.mapToGlobal(QPoint(0, -menu_hint.height()))
        
        self.removeMenu.exec(pos)

    def show_remove_menu(self):
        self.show_clear_menu()

    def show_playlist_context_menu(self, item, pos):
        # Don't auto-select single item when multi-select is already in effect
        if not item.isSelected():
            
            self.playlistList.clearSelection()
            item.setSelected(True)
            
            self.playlistList.setCurrentItem(item)

        
        selected_count = len(self.playlistList.selectedItems())

        menu = QMenu(self)
        if getattr(self, 'is_full_screen', False):
            menu.setWindowFlags(
                menu.windowFlags() | Qt.WindowType.WindowStaysOnTopHint
            )
        menu.setStyleSheet(MENU_STYLE)

        if selected_count > 1:
            # Multi-selection: check for MJPEGs
            mjpeg_items = self.get_selected_mjpeg_items()
            if mjpeg_items:
                menu.addAction(f"{tr('export_photo')} ({len(mjpeg_items)})", lambda: self.bulk_export_motion_jpg_photos(mjpeg_items))
                menu.addAction(f"{tr('export_video')} ({len(mjpeg_items)})", lambda: self.bulk_export_motion_jpg_videos(mjpeg_items))
            
            menu.addAction(f"{tr('delete_file')} ({selected_count})", lambda: QTimer.singleShot(0, self.delete_selected_playlist_items))
            menu.addAction(f"{tr('remove_selected')} ({selected_count})", self.remove_from_playlist)
        else:
            # Single item: full context menu
            
            menu.addAction(tr('rename'), lambda: QTimer.singleShot(0, lambda: self.rename_playlist_item(item)))
            
            menu.addAction(tr('open_in_new_window'), lambda: self.open_in_new_window(item))

            # Motion JPG export actions
            filePath = item.data(Qt.ItemDataRole.UserRole)
            if filePath and hasattr(self, 'load_comparison_video'):
                menu.addAction(tr('compare_load'), lambda: self.load_comparison_video(filePath))
            
            import os
            is_current = False
            if filePath and self.currentFilePath:
                is_current = os.path.normcase(os.path.normpath(filePath)) == os.path.normcase(os.path.normpath(self.currentFilePath))
            
            if is_current and hasattr(self, 'current_cache_index') and getattr(self, 'cached_frame_dict', None) and self.current_cache_index in self.cached_frame_dict:
                menu.addAction(tr('replace_thumbnail_current_frame'), lambda: self.replace_thumbnail_with_current_frame(item))

            from utils import get_embedded_video_offset
            offset = get_embedded_video_offset(filePath) if filePath else None
            if offset is not None:
                menu.addAction(tr('export_photo'), lambda: self.export_motion_jpg_photo(item))
                menu.addAction(tr('export_video'), lambda: self.export_motion_jpg_video(item))

            
            menu.addAction(tr('remove_selected'), self.remove_from_playlist)
            
            menu.addAction(tr('delete_file'), lambda: QTimer.singleShot(0, lambda: self.delete_playlist_item(item)))

        menu.exec(pos)

    def get_selected_mjpeg_items(self):
        from utils import get_embedded_video_offset
        mjpeg_items = []
        
        for sel_item in self.playlistList.selectedItems():
            filePath = sel_item.data(Qt.ItemDataRole.UserRole)
            if filePath:
                offset = get_embedded_video_offset(filePath)
                if offset is not None:
                    mjpeg_items.append((sel_item, filePath, offset))
        return mjpeg_items

    def bulk_export_motion_jpg_photos(self, mjpeg_items):
        from PyQt6.QtWidgets import QMessageBox
        from mixins.file_dialog import MediaFileDialog
        import os

        if not mjpeg_items:
            return

        export_dir = MediaFileDialog.get_existing_directory(
            self, getattr(self, 'config', {}), title=tr('select_folder')
        )
        if not export_dir:
            return

        success_count = 0
        errors = []
        for _, filePath, offset in mjpeg_items:
            try:
                base = os.path.splitext(os.path.basename(filePath))[0]
                target_path = os.path.join(export_dir, f"{base}_photo.jpg")
                with open(filePath, 'rb') as f:
                    data = f.read(offset)
                with open(target_path, 'wb') as f:
                    f.write(data)
                success_count += 1
            except Exception as e:
                errors.append(f"{os.path.basename(filePath)}: {e}")

        if errors:
            QMessageBox.warning(
                self,
                tr('error') or "Error",
                f"Exported {success_count} photos. Failures:\n" + "\n".join(errors)
            )
        else:
            QMessageBox.information(
                self,
                tr('info') or "Information",
                f"Successfully exported {success_count} photos to {export_dir}."
            )

    def bulk_export_motion_jpg_videos(self, mjpeg_items):
        from PyQt6.QtWidgets import QMessageBox
        from mixins.file_dialog import MediaFileDialog
        import os

        if not mjpeg_items:
            return

        export_dir = MediaFileDialog.get_existing_directory(
            self, getattr(self, 'config', {}), title=tr('select_folder')
        )
        if not export_dir:
            return

        success_count = 0
        errors = []
        for _, filePath, offset in mjpeg_items:
            try:
                base = os.path.splitext(os.path.basename(filePath))[0]
                target_path = os.path.join(export_dir, f"{base}_video.mp4")
                with open(filePath, 'rb') as f:
                    f.seek(offset)
                    data = f.read()
                with open(target_path, 'wb') as f:
                    f.write(data)
                success_count += 1
            except Exception as e:
                errors.append(f"{os.path.basename(filePath)}: {e}")

        if errors:
            QMessageBox.warning(
                self,
                tr('error') or "Error",
                f"Exported {success_count} videos. Failures:\n" + "\n".join(errors)
            )
        else:
            QMessageBox.information(
                self,
                tr('info') or "Information",
                f"Successfully exported {success_count} videos to {export_dir}."
            )

    def export_motion_jpg_photo(self, item):
        from PyQt6.QtWidgets import QMessageBox
        from mixins.file_dialog import MediaFileDialog
        from utils import get_embedded_video_offset
        import os

        filePath = item.data(Qt.ItemDataRole.UserRole)
        if not filePath or not os.path.exists(filePath):
            return

        offset = get_embedded_video_offset(filePath)
        if offset is None:
            QMessageBox.warning(self, tr('warning') or "Warning", tr('invalid_motion_jpg'))
            return

        # Prepare default filename: original name + _photo.jpg
        base, ext = os.path.splitext(os.path.basename(filePath))
        default_name = f"{base}_photo.jpg"

        save_path = MediaFileDialog.get_save_file(
            self,
            getattr(self, 'config', {}),
            title=tr('export_photo'),
            default_name=default_name,
            initial_dir=os.path.dirname(filePath),
            filters=[("JPEG Image (*.jpg *.jpeg)", ('.jpg', '.jpeg')), ("All Files (*)", ())],
        )

        if save_path:
            try:
                with open(filePath, 'rb') as f:
                    data = f.read(offset)
                with open(save_path, 'wb') as f:
                    f.write(data)
            except Exception as e:
                QMessageBox.critical(self, tr('error') or "Error", tr('export_photo_failed') + str(e))

    def export_motion_jpg_video(self, item):
        from PyQt6.QtWidgets import QMessageBox
        from mixins.file_dialog import MediaFileDialog
        from utils import get_embedded_video_offset
        import os

        filePath = item.data(Qt.ItemDataRole.UserRole)
        if not filePath or not os.path.exists(filePath):
            return

        offset = get_embedded_video_offset(filePath)
        if offset is None:
            QMessageBox.warning(self, tr('warning') or "Warning", tr('invalid_motion_jpg'))
            return

        # Prepare default filename: original name + _video.mp4
        base, ext = os.path.splitext(os.path.basename(filePath))
        default_name = f"{base}_video.mp4"

        save_path = MediaFileDialog.get_save_file(
            self,
            getattr(self, 'config', {}),
            title=tr('export_video'),
            default_name=default_name,
            initial_dir=os.path.dirname(filePath),
            filters=[("MP4 Video (*.mp4)", ('.mp4',)), ("All Files (*)", ())],
        )

        if save_path:
            try:
                with open(filePath, 'rb') as f:
                    f.seek(offset)
                    data = f.read()
                with open(save_path, 'wb') as f:
                    f.write(data)
            except Exception as e:
                QMessageBox.critical(self, tr('error') or "Error", f"Failed to export video: {e}")

    def replace_thumbnail_with_current_frame(self, item):
        if not hasattr(self, 'current_cache_index') or not getattr(self, 'cached_frame_dict', None):
            return
            
        if self.current_cache_index not in self.cached_frame_dict:
            return
            
        data = self.cached_frame_dict[self.current_cache_index]
        from PyQt6.QtGui import QImage, QPixmap, QIcon, QPainter
        from PyQt6.QtCore import Qt
        from qfluentwidgets import InfoBar, InfoBarPosition
        
        img = QImage()
        if isinstance(data, bytes):
            img.loadFromData(data)
        elif isinstance(data, str):
            img.load(data)
            
        if not img.isNull():
            pixmap = QPixmap.fromImage(img)
            thumb = pixmap.scaled(160, 160, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            final_thumb = QPixmap(160, 160)
            final_thumb.fill(Qt.GlobalColor.transparent)
            painter = QPainter(final_thumb)
            x = (160 - thumb.width()) // 2
            y = (160 - thumb.height()) // 2
            painter.drawPixmap(x, y, thumb)
            painter.end()
            
            item.setIcon(QIcon(final_thumb))
            
            # Refresh layout without reloading thumbnails so the new icon is preserved
            if hasattr(self, 'update_playlist_layout'):
                self.update_playlist_layout(force_reload_thumbs=False)
                
            InfoBar.success(
                title=tr('replace_thumbnail_current_frame'),
                content=tr('thumbnail_replaced_success'),
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                position=InfoBarPosition.TOP,
                duration=3000,
                parent=self
            )
