"""Standards-compliant local QR encoding via the already installed OpenCV codec."""
import cv2


def qr_svg(text):
    if not isinstance(text,str) or len(text.encode())>512:raise ValueError('二维码链接过长')
    matrix=cv2.QRCodeEncoder_create().encode(text)
    size=matrix.shape[0];quiet=4
    cells=' '.join(f'M{x+quiet},{y+quiet}h1v1h-1z' for y in range(size) for x in range(size) if matrix[y,x]==0)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size+8} {size+8}" role="img" aria-label="加入拾页房间二维码"><rect width="100%" height="100%" fill="white"/><path d="{cells}" fill="#1f3a32"/></svg>'
