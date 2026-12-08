---
bump: patch
title: Send Zalo attachments through the live MCP and retain outbox data
---
## vi
### Sửa lỗi
- Gửi ảnh Zalo bằng kết nối đang hoạt động, giữ tệp nguồn và bản sao outbox khi gửi thành công hoặc gặp lỗi.
- Giữ giới hạn 50 ảnh; dừng khi một lượt gửi lỗi và báo phần đã gửi để tránh gửi trùng.

## en
### Fixed
- Send Zalo images through the active connection and retain source and outbox files after success or failure.
- Preserve the 50-image limit; stop on a failed batch and report confirmed progress to avoid duplicate sends.
