import React, { useEffect, useRef, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Plus,
  Images,
  Upload,
  Camera,
  Scissors,
  Check,
  Pin,
  ChevronLeft,
  ChevronRight,
  X,
  ArrowLeftRight,
} from 'lucide-react';
import { PhotoItem, StorylineOption } from '../types/shiye';
import { TEAM_MEMBERS } from '../data/mock_activity';
import { DraggableAppleSheet } from './AppleMorphingPrimitives';

interface AppleAlbumCarouselProps {
  photos: PhotoItem[];
  storyline: StorylineOption;
  onSelectForJournal: (photoId: string) => void;
  onSetHeroPhoto?: (photoId: string) => void;
  onToggleMustKeep?: (photoId: string) => void;
  onOpenBrushCutout?: (photo: PhotoItem) => void;
  compact?: boolean;
}

export const AppleAlbumCarousel: React.FC<AppleAlbumCarouselProps> = ({
  photos,
  storyline,
  onSelectForJournal,
  onSetHeroPhoto,
  onToggleMustKeep,
  onOpenBrushCutout,
  compact = false,
}) => {
  const [activeIdx, setActiveIdx] = useState(0);
  const [wheelOpen, setWheelOpen] = useState(false);
  const [wheelAngle, setWheelAngle] = useState(0);
  const [isSpinning, setIsSpinning] = useState(false);
  const stageRef = useRef<HTMLDivElement>(null);
  const longPressTimer = useRef<number | null>(null);
  const dragStartRef = useRef<{ x: number; moved: boolean } | null>(null);
  const spinRef = useRef<{ lastPointerAngle: number; startWheelAngle: number; moved: boolean } | null>(null);

  const count = photos.length;
  const wrapIdx = (i: number) => ((i % count) + count) % count;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && wheelOpen) {
        setWheelOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
      if (longPressTimer.current) window.clearTimeout(longPressTimer.current);
    };
  }, [wheelOpen]);

  if (count === 0) return null;

  const activePhoto = photos[wrapIdx(activeIdx)];
  const activeMember = TEAM_MEMBERS[activePhoto.uploaderId];
  const isInJournal = storyline.selectedPhotoIds.includes(activePhoto.id);

  const stepCarousel = (delta: number) => {
    setActiveIdx((prev) => wrapIdx(prev + delta));
  };

  const clearLongPress = () => {
    if (longPressTimer.current) {
      window.clearTimeout(longPressTimer.current);
      longPressTimer.current = null;
    }
  };

  const getPointerAngleDeg = (clientX: number, clientY: number) => {
    const rect = stageRef.current?.getBoundingClientRect();
    if (!rect) return 0;
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    return (Math.atan2(clientY - cy, clientX - cx) * 180) / Math.PI;
  };

  const computeClosestIndex = (angleDeg: number) => {
    const step = 360 / count;
    let bestIdx = 0;
    let bestDist = 999;
    for (let i = 0; i < count; i++) {
      const a = (((i * step + angleDeg) % 360) + 540) % 360 - 180; // -180..180, 0 = 12 o'clock
      if (Math.abs(a) < bestDist) {
        bestDist = Math.abs(a);
        bestIdx = i;
      }
    }
    return bestIdx;
  };

  const visibleOffsets = [-2, -1, 0, 1, 2];
  const discRadius = compact ? 104 : 120;
  const stepAngle = 360 / count;

  return (
    <div className="relative select-none">
      {/* Stage Area */}
      <div
        ref={stageRef}
        onWheel={(e) => {
          if (wheelOpen) {
            setWheelAngle((prev) => {
              const next = prev + (e.deltaX + e.deltaY) * 0.25;
              setActiveIdx(computeClosestIndex(next));
              return next;
            });
            return;
          }
          if (Math.abs(e.deltaX) > 18 || Math.abs(e.deltaY) > 25) {
            stepCarousel(e.deltaX > 0 || e.deltaY > 0 ? 1 : -1);
          }
        }}
        onPointerDown={(e) => {
          if (wheelOpen) {
            e.currentTarget.setPointerCapture(e.pointerId);
            setIsSpinning(true);
            spinRef.current = {
              lastPointerAngle: getPointerAngleDeg(e.clientX, e.clientY),
              startWheelAngle: wheelAngle,
              moved: false,
            };
          }
        }}
        onPointerMove={(e) => {
          if (wheelOpen && spinRef.current) {
            const cur = getPointerAngleDeg(e.clientX, e.clientY);
            let delta = cur - spinRef.current.lastPointerAngle;
            if (delta > 180) delta -= 360;
            if (delta < -180) delta += 360;
            if (Math.abs(delta) > 1.5) spinRef.current.moved = true;
            spinRef.current.lastPointerAngle = cur;
            setWheelAngle((prev) => {
              const next = prev + delta;
              setActiveIdx(computeClosestIndex(next));
              return next;
            });
          }
        }}
        onPointerUp={(e) => {
          if (wheelOpen && spinRef.current) {
            if (e.currentTarget.hasPointerCapture(e.pointerId)) {
              e.currentTarget.releasePointerCapture(e.pointerId);
            }
            const wasMoved = spinRef.current.moved;
            spinRef.current = null;
            setIsSpinning(false);
            // Snap gently to nearest slot on release
            const snappedIdx = computeClosestIndex(wheelAngle);
            setActiveIdx(snappedIdx);
            if (!wasMoved && e.target === e.currentTarget) {
              setWheelOpen(false);
            }
          }
        }}
        className={`relative flex w-full touch-none items-center justify-center overflow-hidden rounded-2xl border border-black/[0.06] bg-gradient-to-b from-[#FBF9F5] to-[#F4F1EA] ${
          compact ? 'h-[340px]' : 'h-[380px]'
        }`}
        style={{ perspective: '1200px' }}
      >
        <AnimatePresence mode="wait">
          {!wheelOpen ? (
            /* MODE 1: 3D Album CoverFlow Infinite Horizontal Carousel */
            <motion.div
              key="coverflow"
              initial={{ opacity: 0, scale: 0.96 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.96 }}
              transition={{ type: 'spring', bounce: 0, duration: 0.28 }}
              onPointerDown={(e) => {
                dragStartRef.current = { x: e.clientX, moved: false };
                clearLongPress();
                const startX = e.clientX;
                const startY = e.clientY;
                longPressTimer.current = window.setTimeout(() => {
                  if (dragStartRef.current && !dragStartRef.current.moved) {
                    const initialAngle = -(activeIdx * stepAngle);
                    setWheelAngle(initialAngle);
                    setWheelOpen(true);
                    setIsSpinning(true);
                    spinRef.current = {
                      lastPointerAngle: getPointerAngleDeg(startX, startY),
                      startWheelAngle: initialAngle,
                      moved: false,
                    };
                    dragStartRef.current = null;
                  }
                }, 240);
              }}
              onPointerMove={(e) => {
                if (!dragStartRef.current) return;
                const dx = e.clientX - dragStartRef.current.x;
                if (Math.abs(dx) > 10) {
                  dragStartRef.current.moved = true;
                  clearLongPress();
                }
                if (Math.abs(dx) > 48) {
                  stepCarousel(dx < 0 ? 1 : -1);
                  dragStartRef.current.x = e.clientX;
                }
              }}
              onPointerUp={() => {
                clearLongPress();
                dragStartRef.current = null;
              }}
              onPointerLeave={() => {
                clearLongPress();
                dragStartRef.current = null;
              }}
              className="relative flex h-full w-full cursor-grab items-center justify-center active:cursor-grabbing"
            >
              {visibleOffsets.map((offset) => {
                const idx = wrapIdx(activeIdx + offset);
                const photo = photos[idx];
                const member = TEAM_MEMBERS[photo.uploaderId];
                const isCenter = offset === 0;
                const inPage = storyline.selectedPhotoIds.includes(photo.id);

                const translateX = offset * (compact ? 145 : 172);
                const rotateY = offset * -26;
                const scale = isCenter ? 1 : offset === -1 || offset === 1 ? 0.83 : 0.68;
                const zIndex = 30 - Math.abs(offset) * 5;
                const opacity = Math.abs(offset) === 2 ? 0.55 : isCenter ? 1 : 0.86;

                return (
                  <motion.div
                    key={`${offset}-${photo.id}`}
                    animate={{
                      x: translateX,
                      rotateY,
                      scale,
                      opacity,
                    }}
                    transition={{ type: 'spring', stiffness: 320, damping: 30 }}
                    style={{ zIndex, transformStyle: 'preserve-3d' }}
                    onClick={(e) => {
                      e.stopPropagation();
                      if (!isCenter) stepCarousel(offset);
                    }}
                    className={`absolute flex flex-col overflow-hidden rounded-2xl bg-white p-2 shadow-[0_18px_42px_rgba(0,0,0,0.12)] ring-1 ring-black/[0.06] ${
                      compact ? 'w-52' : 'w-60'
                    } ${isCenter ? 'ring-[#C86D51]/45' : 'cursor-pointer'}`}
                  >
                    <div className="relative aspect-[4/3] w-full overflow-hidden rounded-xl bg-zinc-100">
                      <img
                        src={photo.url}
                        alt={photo.title}
                        className="pointer-events-none h-full w-full object-cover"
                      />
                      <span
                        style={{ backgroundColor: member.avatarColor }}
                        className="absolute left-2 top-2 h-2.5 w-2.5 rounded-full ring-1 ring-white shadow-xs"
                      />
                      {inPage && (
                        <span className="absolute right-2 top-2 flex h-5 w-5 items-center justify-center rounded-full bg-[#C86D51] text-white shadow-xs">
                          <Check className="h-3 w-3 stroke-[2.5]" />
                        </span>
                      )}
                    </div>
                  </motion.div>
                );
              })}

              <button
                onClick={(e) => {
                  e.stopPropagation();
                  stepCarousel(-1);
                }}
                className="apple-glass-pill apple-press absolute left-3 top-1/2 z-40 flex h-9 w-9 -translate-y-1/2 items-center justify-center rounded-full text-[#1D1D1F]"
                aria-label="上一张"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  stepCarousel(1);
                }}
                className="apple-glass-pill apple-press absolute right-3 top-1/2 z-40 flex h-9 w-9 -translate-y-1/2 items-center justify-center rounded-full text-[#1D1D1F]"
                aria-label="下一张"
              >
                <ChevronRight className="h-4 w-4" />
              </button>
            </motion.div>
          ) : (
            /* MODE 2: 360° Rotatable Fan-to-Disc Turntable Wheel */
            <motion.div
              key="fan-disc"
              initial={{ opacity: 0, scale: 0.85, filter: 'blur(4px)' }}
              animate={{ opacity: 1, scale: 1, filter: 'blur(0px)' }}
              exit={{ opacity: 0, scale: 0.9, filter: 'blur(3px)' }}
              transition={{ type: 'spring', bounce: 0.16, duration: 0.36 }}
              className="relative flex h-full w-full cursor-grab items-center justify-center active:cursor-grabbing"
            >
              {/* Circular Disc Ring Track */}
              <div
                aria-hidden
                style={{ width: discRadius * 2 + 24, height: discRadius * 2 + 24 }}
                className="pointer-events-none absolute rounded-full border border-dashed border-[#C86D51]/30 bg-[#C86D51]/[0.03]"
              />

              {/* 12-o'clock Apex Selection Pointer */}
              <div
                aria-hidden
                className="pointer-events-none absolute top-3 z-40 h-2 w-2 rounded-full bg-[#C86D51] shadow-sm"
              />

              {/* 360° Arranged Photo Cards */}
              {photos.map((photo, i) => {
                const member = TEAM_MEMBERS[photo.uploaderId];
                const deg = i * stepAngle + wheelAngle;
                const rad = ((deg - 90) * Math.PI) / 180;
                const x = Math.cos(rad) * discRadius;
                const y = Math.sin(rad) * discRadius;
                const isApex = i === wrapIdx(activeIdx);
                const inPage = storyline.selectedPhotoIds.includes(photo.id);

                return (
                  <motion.button
                    key={`disc-${photo.id}`}
                    type="button"
                    initial={{ x: 0, y: 0, scale: 0.4, opacity: 0 }}
                    animate={{
                      x,
                      y,
                      scale: isApex ? 1.18 : 0.86,
                      opacity: isApex ? 1 : 0.82,
                    }}
                    transition={
                      isSpinning
                        ? { type: 'spring', stiffness: 520, damping: 36 }
                        : { type: 'spring', stiffness: 320, damping: 24, delay: i * 0.02 }
                    }
                    style={{ zIndex: isApex ? 35 : 20 }}
                    onClick={(e) => {
                      e.stopPropagation();
                      if (spinRef.current?.moved) return;
                      if (isApex) {
                        onSelectForJournal(photo.id);
                        setWheelOpen(false);
                      } else {
                        setActiveIdx(i);
                        setWheelAngle(-(i * stepAngle));
                      }
                    }}
                    className={`absolute w-20 overflow-hidden rounded-xl bg-white p-1 text-left shadow-lg ring-1 ${
                      isApex
                        ? 'ring-2 ring-[#C86D51] shadow-[0_14px_28px_rgba(200,109,81,0.28)]'
                        : 'ring-black/[0.08]'
                    }`}
                  >
                    <div className="relative aspect-[4/3] w-full overflow-hidden rounded-lg bg-zinc-100">
                      <img
                        src={photo.url}
                        alt={photo.title}
                        className="pointer-events-none h-full w-full object-cover"
                      />
                      <span
                        style={{ backgroundColor: member.avatarColor }}
                        className="absolute left-1 top-1 h-2 w-2 rounded-full ring-1 ring-white"
                      />
                      {inPage && (
                        <span className="absolute right-1 top-1 flex h-3.5 w-3.5 items-center justify-center rounded-full bg-[#C86D51] text-white">
                          <Check className="h-2 w-2 stroke-[3]" />
                        </span>
                      )}
                    </div>
                  </motion.button>
                );
              })}

              {/* Center Turntable Hub */}
              <div
                onClick={(e) => {
                  e.stopPropagation();
                  onSelectForJournal(activePhoto.id);
                  setWheelOpen(false);
                }}
                className="apple-glass-pill apple-press relative z-40 flex h-20 w-20 cursor-pointer flex-col items-center justify-center rounded-full p-2 text-center"
              >
                <span className="line-clamp-1 text-[10px] font-semibold text-[#1D1D1F]">
                  {activePhoto.title}
                </span>
                <span className="mt-1 rounded-full bg-[#1C1917] px-2 py-0.5 text-[9px] font-medium text-[#FAF8F5]">
                  {isInJournal ? '已选入' : '选入'}
                </span>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* Center Card Quick Actions Bar */}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-black/[0.06] bg-white px-3.5 py-2.5">
        <div className="flex items-center gap-2.5">
          <span
            className="h-2.5 w-2.5 rounded-full"
            style={{ backgroundColor: activeMember.avatarColor }}
          />
          <div className="text-xs">
            <span className="font-semibold text-[#1D1D1F]">{activePhoto.title}</span>
            <span className="ml-2 text-[#86868B]">
              {activeMember.name} · {activePhoto.groupName}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            onClick={() => onSelectForJournal(activePhoto.id)}
            aria-label="选入或移出"
            className={`apple-press inline-flex h-8 w-8 items-center justify-center rounded-full ${
              isInJournal
                ? 'bg-[#C86D51] text-white shadow-xs'
                : 'bg-black/[0.05] text-[#1C1917] hover:bg-black/[0.08]'
            }`}
          >
            <Check className="h-3.5 w-3.5" />
          </button>

          {onSetHeroPhoto && (
            <button
              onClick={() => onSetHeroPhoto(activePhoto.id)}
              aria-label="设为主图"
              className="apple-press inline-flex h-8 w-8 items-center justify-center rounded-full bg-black/[0.05] text-[#1D1D1F] hover:bg-black/[0.08]"
            >
              <ArrowLeftRight className="h-3.5 w-3.5" />
            </button>
          )}

          {onToggleMustKeep && (
            <button
              onClick={() => onToggleMustKeep(activePhoto.id)}
              aria-label="必留"
              className={`apple-press inline-flex h-8 w-8 items-center justify-center rounded-full ${
                activePhoto.isMustKeep
                  ? 'bg-[#1D1D1F] text-white'
                  : 'bg-black/[0.05] text-[#1D1D1F] hover:bg-black/[0.08]'
              }`}
            >
              <Pin className="h-3.5 w-3.5" />
            </button>
          )}

          {onOpenBrushCutout && (
            <button
              onClick={() => onOpenBrushCutout(activePhoto)}
              aria-label="抠贴纸"
              className="apple-press inline-flex h-8 w-8 items-center justify-center rounded-full bg-black/[0.05] text-[#1D1D1F] hover:bg-black/[0.08]"
            >
              <Scissors className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      </div>
    </div>
  );
};

interface AppleAddPhotoCascadeProps {
  onOpenAlbumWheel: () => void;
  onUploadLocalFile: () => void;
  onSimulateCapture: () => void;
  iconOnly?: boolean;
  label?: string;
  align?: 'left' | 'right';
  direction?: 'up' | 'down';
}

export const AppleAddPhotoCascade: React.FC<AppleAddPhotoCascadeProps> = ({
  onOpenAlbumWheel,
  onUploadLocalFile,
  onSimulateCapture,
  iconOnly = false,
  label = '添加照片',
  align = 'left',
  direction = 'up',
}) => {
  const [open, setOpen] = useState(false);

  const items = [
    {
      id: 'wheel',
      title: '相册选图',
      icon: Images,
      color: '#1C1917',
      action: onOpenAlbumWheel,
    },
    {
      id: 'upload',
      title: '本地照片',
      icon: Upload,
      color: '#5F7A6E',
      action: onUploadLocalFile,
    },
    {
      id: 'capture',
      title: '相机补拍',
      icon: Camera,
      color: '#C86D51',
      action: onSimulateCapture,
    },
  ];

  const origin =
    direction === 'up'
      ? align === 'right'
        ? 'bottom right'
        : 'bottom left'
      : align === 'right'
      ? 'top right'
      : 'top left';

  return (
    <div className="relative inline-block">
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          setOpen((v) => !v);
        }}
        title={label}
        className={`apple-press inline-flex items-center justify-center rounded-full font-medium shadow-xs ${
          iconOnly ? 'h-8 w-8' : 'gap-1.5 px-3.5 py-1.5 text-xs'
        } ${
          open
            ? 'bg-[#C86D51] text-white'
            : 'bg-[#1C1917] text-[#FAF8F5] hover:bg-[#292524]'
        }`}
      >
        <motion.span
          animate={{ rotate: open ? 45 : 0 }}
          transition={{ type: 'spring', stiffness: 460, damping: 24 }}
          className="inline-flex"
        >
          <Plus className="h-4 w-4" />
        </motion.span>
        {!iconOnly && <span>{label}</span>}
      </button>

      <AnimatePresence>
        {open && (
          <>
            <div
              onClick={() => setOpen(false)}
              className="fixed inset-0 z-30"
              aria-hidden
            />
            <motion.div
              initial={{
                opacity: 0,
                scale: 0.92,
                y: direction === 'up' ? 6 : -6,
                filter: 'blur(6px)',
              }}
              animate={{ opacity: 1, scale: 1, y: 0, filter: 'blur(0px)' }}
              exit={{
                opacity: 0,
                scale: 0.94,
                y: direction === 'up' ? 4 : -4,
                filter: 'blur(4px)',
              }}
              transition={{ type: 'spring', bounce: 0.08, duration: 0.24 }}
              style={{ transformOrigin: origin }}
              className={`apple-popover absolute z-40 min-w-[164px] divide-y divide-black/[0.06] overflow-hidden rounded-[18px] p-1 ${
                direction === 'up' ? 'bottom-11' : 'top-10'
              } ${align === 'right' ? 'right-0' : 'left-0'}`}
            >
              {items.map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      setOpen(false);
                      item.action();
                    }}
                    className="apple-press flex w-full items-center justify-between gap-3 rounded-[13px] px-3 py-2 text-left text-[13px] font-medium text-[#1C1917] transition-colors hover:bg-black/[0.045]"
                  >
                    <span>{item.title}</span>
                    <Icon className="h-4 w-4 shrink-0" style={{ color: item.color }} />
                  </button>
                );
              })}
            </motion.div>
          </>
        )}
      </AnimatePresence>
    </div>
  );
};

interface AppleAlbumCarouselModalProps {
  isOpen: boolean;
  photos: PhotoItem[];
  storyline: StorylineOption;
  onClose: () => void;
  onSelectForJournal: (photoId: string) => void;
  onSetHeroPhoto: (photoId: string) => void;
  onToggleMustKeep: (photoId: string) => void;
  onOpenBrushCutout?: (photo: PhotoItem) => void;
}

export const AppleAlbumCarouselModal: React.FC<AppleAlbumCarouselModalProps> = ({
  isOpen,
  photos,
  storyline,
  onClose,
  onSelectForJournal,
  onSetHeroPhoto,
  onToggleMustKeep,
  onOpenBrushCutout,
}) => {
  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.22 }}
          onClick={onClose}
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/30 p-0 backdrop-blur-sm sm:items-center sm:p-4"
        >
          <DraggableAppleSheet
            onClose={onClose}
            className="w-full max-w-3xl rounded-t-[26px] p-6 pt-3 sm:rounded-[24px]"
          >
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-base font-semibold tracking-tight text-[#1D1D1F]">
                相片集
              </h3>
              <button
                onClick={onClose}
                className="apple-press flex h-8 w-8 items-center justify-center rounded-full bg-black/[0.05] text-[#86868B] hover:text-[#1D1D1F]"
                aria-label="关闭"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <AppleAlbumCarousel
              photos={photos}
              storyline={storyline}
              onSelectForJournal={onSelectForJournal}
              onSetHeroPhoto={onSetHeroPhoto}
              onToggleMustKeep={onToggleMustKeep}
              onOpenBrushCutout={onOpenBrushCutout ? (ph) => {
                onClose();
                onOpenBrushCutout(ph);
              } : undefined}
            />
          </DraggableAppleSheet>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
