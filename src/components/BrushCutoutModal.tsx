import React, { useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { X, Paintbrush, Eraser, Sparkles, RotateCcw } from 'lucide-react';
import { PhotoItem } from '../types/shiye';
import { DraggableAppleSheet } from './AppleMorphingPrimitives';

interface BrushCutoutModalProps {
  photo: PhotoItem | null;
  onClose: () => void;
  onSaveSticker: (photoId: string, label: string, imageUrl: string, hasBorder: boolean) => void;
}

export const BrushCutoutModal: React.FC<BrushCutoutModalProps> = ({
  photo,
  onClose,
  onSaveSticker,
}) => {
  const maskCanvasRef = useRef<HTMLCanvasElement>(null);
  const [mode, setMode] = useState<'positive' | 'negative'>('positive');
  const [isDrawing, setIsDrawing] = useState(false);
  const [hasStroke, setHasStroke] = useState(false);
  const [hasBorder, setHasBorder] = useState(true);
  const [label, setLabel] = useState('手作贴纸');

  useEffect(() => {
    if (photo) {
      setLabel(photo.stickerLabel || photo.title.slice(0, 8));
      setHasStroke(false);
      const canvas = maskCanvasRef.current;
      if (canvas) {
        canvas.getContext('2d')?.clearRect(0, 0, canvas.width, canvas.height);
      }
    }
  }, [photo]);

  const handleExtract = () => {
    const maskCanvas = maskCanvasRef.current;
    if (!maskCanvas || !photo) return;

    const img = new Image();
    img.onload = () => {
      const w = 320;
      const h = 240;
      const work = document.createElement('canvas');
      work.width = w;
      work.height = h;
      const wctx = work.getContext('2d')!;
      wctx.drawImage(img, 0, 0, w, h);

      const mScaled = document.createElement('canvas');
      mScaled.width = w;
      mScaled.height = h;
      const mctx = mScaled.getContext('2d')!;
      mctx.drawImage(maskCanvas, 0, 0, w, h);

      const imgPixels = wctx.getImageData(0, 0, w, h);
      const maskPixels = mctx.getImageData(0, 0, w, h).data;

      // 1. Sample foreground RGB cluster from user's positive strokes
      let sumR = 0,
        sumG = 0,
        sumB = 0,
        cnt = 0;
      let minX = w,
        minY = h,
        maxX = 0,
        maxY = 0;

      for (let y = 0; y < h; y++) {
        for (let x = 0; x < w; x++) {
          const idx = (y * w + x) * 4;
          if (maskPixels[idx + 3] > 20) {
            sumR += imgPixels.data[idx];
            sumG += imgPixels.data[idx + 1];
            sumB += imgPixels.data[idx + 2];
            cnt++;
            if (x < minX) minX = x;
            if (x > maxX) maxX = x;
            if (y < minY) minY = y;
            if (y > maxY) maxY = y;
          }
        }
      }

      // Fallback center region if user clicked extract without painting
      if (cnt < 10) {
        minX = Math.floor(w * 0.25);
        maxX = Math.floor(w * 0.75);
        minY = Math.floor(h * 0.2);
        maxY = Math.floor(h * 0.8);
        for (let y = minY; y < maxY; y += 2) {
          for (let x = minX; x < maxX; x += 2) {
            const idx = (y * w + x) * 4;
            sumR += imgPixels.data[idx];
            sumG += imgPixels.data[idx + 1];
            sumB += imgPixels.data[idx + 2];
            cnt++;
          }
        }
      }

      const meanR = sumR / Math.max(1, cnt);
      const meanG = sumG / Math.max(1, cnt);
      const meanB = sumB / Math.max(1, cnt);

      // Expand crop box slightly around painted area
      const pad = 28;
      const cx0 = Math.max(0, minX - pad);
      const cy0 = Math.max(0, minY - pad);
      const cx1 = Math.min(w, maxX + pad);
      const cy1 = Math.min(h, maxY + pad);
      const cw = Math.max(40, cx1 - cx0);
      const ch = Math.max(40, cy1 - cy0);

      // 2. Pixel-level color-distance + spatial foreground alpha segmentation
      const out = document.createElement('canvas');
      out.width = cw;
      out.height = ch;
      const octx = out.getContext('2d')!;
      const outData = octx.createImageData(cw, ch);

      const centerX = (minX + maxX) / 2;
      const centerY = (minY + maxY) / 2;
      const maxRadius = Math.max(cw, ch) * 0.55;

      for (let y = cy0; y < cy1; y++) {
        for (let x = cx0; x < cx1; x++) {
          const sIdx = (y * w + x) * 4;
          const dIdx = ((y - cy0) * cw + (x - cx0)) * 4;
          const r = imgPixels.data[sIdx];
          const g = imgPixels.data[sIdx + 1];
          const b = imgPixels.data[sIdx + 2];

          const painted = maskPixels[sIdx + 3] > 20;
          const colorDist = Math.hypot(r - meanR, g - meanG, b - meanB);
          const spatialDist = Math.hypot(x - centerX, y - centerY);

          let alpha = 0;
          if (painted) {
            alpha = 255;
          } else if (spatialDist < maxRadius) {
            if (colorDist < 58) {
              alpha = 255;
            } else if (colorDist < 85) {
              alpha = Math.round(255 * (1 - (colorDist - 58) / 27));
            }
          }

          outData.data[dIdx] = r;
          outData.data[dIdx + 1] = g;
          outData.data[dIdx + 2] = b;
          outData.data[dIdx + 3] = alpha;
        }
      }

      octx.putImageData(outData, 0, 0);
      onSaveSticker(photo.id, label, out.toDataURL('image/png'), hasBorder);
      onClose();
    };
    img.src = photo.url;
  };

  const getCoords = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const canvas = maskCanvasRef.current!;
    const rect = canvas.getBoundingClientRect();
    return {
      x: ((e.clientX - rect.left) / rect.width) * canvas.width,
      y: ((e.clientY - rect.top) / rect.height) * canvas.height,
    };
  };

  const drawAt = (x: number, y: number) => {
    const canvas = maskCanvasRef.current;
    const ctx = canvas?.getContext('2d');
    if (!canvas || !ctx) return;
    ctx.save();
    if (mode === 'positive') {
      ctx.globalCompositeOperation = 'source-over';
      ctx.fillStyle = 'rgba(24, 24, 27, 0.42)';
      ctx.beginPath();
      ctx.arc(x, y, 20, 0, Math.PI * 2);
      ctx.fill();
    } else {
      ctx.globalCompositeOperation = 'destination-out';
      ctx.beginPath();
      ctx.arc(x, y, 24, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
    setHasStroke(true);
  };

  return (
    <AnimatePresence>
      {photo && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.2 }}
          onClick={onClose}
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/30 p-0 backdrop-blur-sm sm:items-center sm:p-4"
        >
          <DraggableAppleSheet
            onClose={onClose}
            className="w-full max-w-xl rounded-t-[26px] p-6 pt-3 sm:rounded-[24px]"
          >
            <div className="mb-4 flex items-center justify-between">
              <div>
                <h3 className="text-base font-semibold text-[#18181B]">画笔交互抠图</h3>
                <p className="text-xs text-zinc-500">
                  在物体内部涂一笔，系统自动识别前景轮廓并抠除背景生成透明贴纸
                </p>
              </div>
              <button onClick={onClose} aria-label="关闭抠图" className="apple-press rounded-full p-1.5 text-zinc-400 hover:bg-zinc-100">
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5">
                <button
                  onClick={() => setMode('positive')}
                  className={`apple-press inline-flex items-center gap-1 rounded-full px-3 py-1.5 text-xs font-medium transition ${
                    mode === 'positive'
                      ? 'bg-[#18181B] text-white'
                      : 'bg-zinc-100 text-zinc-600 hover:bg-zinc-200'
                  }`}
                >
                  <Paintbrush className="h-3.5 w-3.5" />
                  保留画笔
                </button>
                <button
                  onClick={() => setMode('negative')}
                  className={`apple-press inline-flex items-center gap-1 rounded-full px-3 py-1.5 text-xs font-medium transition ${
                    mode === 'negative'
                      ? 'bg-rose-600 text-white'
                      : 'bg-zinc-100 text-zinc-600 hover:bg-zinc-200'
                  }`}
                >
                  <Eraser className="h-3.5 w-3.5" />
                  去除画笔
                </button>
                <button
                  onClick={() => {
                    const c = maskCanvasRef.current;
                    c?.getContext('2d')?.clearRect(0, 0, c.width, c.height);
                    setHasStroke(false);
                  }}
                  className="apple-press inline-flex items-center gap-1 rounded-full bg-zinc-100 px-2.5 py-1.5 text-xs text-zinc-600 hover:bg-zinc-200"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  重置
                </button>
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setHasBorder((v) => !v)}
                  className={`apple-press inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium ${
                    hasBorder
                      ? 'bg-[#C86D51] text-white'
                      : 'bg-black/[0.06] text-[#78716C]'
                  }`}
                >
                  模切白边
                </button>
                <input
                  type="text"
                  value={label}
                  onChange={(e) => setLabel(e.target.value)}
                  className="w-28 rounded-full border border-zinc-200 px-3 py-1 text-xs focus:border-[#18181B] focus:outline-none"
                />
              </div>
            </div>

            <div className="relative aspect-[16/10] w-full overflow-hidden rounded-xl border border-zinc-200 bg-zinc-100">
              <img src={photo.url} alt={photo.title} className="h-full w-full object-cover select-none" />
              <canvas
                ref={maskCanvasRef}
                width={640}
                height={400}
                onPointerDown={(e) => {
                  setIsDrawing(true);
                  const pt = getCoords(e);
                  drawAt(pt.x, pt.y);
                }}
                onPointerMove={(e) => {
                  if (!isDrawing) return;
                  const pt = getCoords(e);
                  drawAt(pt.x, pt.y);
                }}
                onPointerUp={() => setIsDrawing(false)}
                onPointerLeave={() => setIsDrawing(false)}
                className="absolute inset-0 h-full w-full cursor-crosshair touch-none"
              />
              {!hasStroke && (
                <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
                  <span className="rounded-full bg-black/55 px-4 py-1.5 text-xs font-medium text-white backdrop-blur">
                    在物体内部涂一笔，自动分割轮廓
                  </span>
                </div>
              )}
            </div>

            <div className="mt-4 flex justify-end gap-2">
              <button
                onClick={onClose}
                className="apple-press rounded-full px-4 py-2 text-xs font-medium text-zinc-500 hover:bg-zinc-100"
              >
                取消
              </button>
              <button
                onClick={handleExtract}
                className="apple-press inline-flex items-center gap-1.5 rounded-full bg-[#18181B] px-5 py-2 text-xs font-medium text-white hover:bg-zinc-800"
              >
                <Sparkles className="h-3.5 w-3.5" />
                生成透明轮廓贴纸
              </button>
            </div>
          </DraggableAppleSheet>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
