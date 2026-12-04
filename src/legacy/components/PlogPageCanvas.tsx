import React, { useEffect, useRef, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Pin,
  Scissors,
  ArrowLeftRight,
  Info,
  Trash2,
  BookmarkPlus,
  Check,
  Wand2,
  Pencil,
  ZoomIn,
  ZoomOut,
  RotateCw,
  Square,
} from 'lucide-react';
import {
  FreehandStroke,
  PhotoItem,
  PhotoRole,
  RecordProject,
  StorylineOption,
} from '../types/shiye';
import { TEAM_MEMBERS } from '../data/mock_activity';

export interface PlogPageCanvasProps {
  generatedBackground?: string;
  project: RecordProject;
  storyline: StorylineOption;
  spaciousMode: boolean;
  penActive: boolean;
  penColor: string;
  strokes: FreehandStroke[];
  onAddStroke: (stroke: FreehandStroke) => void;
  onToggleLockPhoto: (photoId: string) => void;
  onChangePhotoRole: (photoId: string, role: PhotoRole) => void;
  onChangePhotoAspect: (photoId: string, aspect: 'landscape' | 'square' | 'portrait') => void;
  onSwapCandidatePhoto: (photoId: string, candidateId: string) => void;
  onOpenBrushCutout: (photo: PhotoItem) => void;
  onUpdateText: (field: 'title' | 'subtitle' | string, value: string) => void;
  onAddStyleSample: (text: string) => void;
  onUpdateStickerPos: (stickerId: string, x: number, y: number) => void;
  onUpdateDoodlePos?: (doodleId: string, x: number, y: number) => void;
  onUpdateStickerProps: (
    stickerId: string,
    patch: Partial<{ scale: number; rotation: number; hasBorder: boolean; isLocked: boolean }>
  ) => void;
  onDeleteSticker: (stickerId: string) => void;
  onDeleteDoodle: (doodleId: string) => void;
  onNotify: (msg: string) => void;
  gachaSeed?: number;
  onSaveFavoriteVariant?: () => void;
  hasAddedBtsSticker?: boolean;
  hasGrownCandidNode?: boolean;
  onAddBtsSticker?: () => void;
  onGrowCandidNode?: () => void;
}

const POLAROID_TILTS = [-0.8, 1.1, -1.2, 0.7, -0.5];

export const PlogPageCanvas: React.FC<PlogPageCanvasProps> = ({
  project,
  storyline,
  generatedBackground,
  spaciousMode,
  penActive,
  penColor,
  strokes,
  onAddStroke,
  onToggleLockPhoto,
  onChangePhotoAspect,
  onSwapCandidatePhoto,
  onOpenBrushCutout,
  onUpdateText,
  onAddStyleSample,
  onUpdateStickerPos,
  onUpdateDoodlePos,
  onUpdateStickerProps,
  onDeleteSticker,
  onDeleteDoodle,
  onNotify,
  gachaSeed = 0,
  onSaveFavoriteVariant,
  hasAddedBtsSticker,
  hasGrownCandidNode,
  onAddBtsSticker,
  onGrowCandidNode,
}) => {
  const [selectedPhotoId, setSelectedPhotoId] = useState<string | null>(null);
  const [selectedStickerId, setSelectedStickerId] = useState<string | null>(null);
  const [showWhyId, setShowWhyId] = useState<string | null>(null);
  const [expandedNoteId, setExpandedNoteId] = useState<string | null>(null);
  const [expandFoldedByAi, setExpandFoldedByAi] = useState(false);
  const [selectedTextField, setSelectedTextField] = useState<string | null>(null);
  const [isEditingText, setIsEditingText] = useState(false);
  const [draftText, setDraftText] = useState('');
  const [currentStroke, setCurrentStroke] = useState<FreehandStroke | null>(null);
  const [parallax, setParallax] = useState({ x: 0, y: 0 });
  const [faceAlertPhotoId, setFaceAlertPhotoId] = useState<string | null>(null);
  const artboardRef = useRef<HTMLDivElement>(null);
  const [draggingId, setDraggingId] = useState<string | null>(null);
  const dragSessionRef = useRef<{
    kind: 'sticker' | 'doodle';
    id: string;
    startX: number;
    startY: number;
    origX: number;
    origY: number;
    moved: boolean;
  } | null>(null);

  const rubberbandPct = (val: number, min = 6, max = 94, dim = 24, c = 0.55) => {
    if (val < min) {
      const over = min - val;
      return min - (over * dim * c) / (dim + c * over);
    }
    if (val > max) {
      const over = val - max;
      return max + (over * dim * c) / (dim + c * over);
    }
    return val;
  };

  const handleElementPointerMove = (e: React.PointerEvent<HTMLElement>) => {
    const sess = dragSessionRef.current;
    if (!sess || !artboardRef.current) return;
    const rect = artboardRef.current.getBoundingClientRect();
    const dxPct = ((e.clientX - sess.startX) / rect.width) * 100;
    const dyPct = ((e.clientY - sess.startY) / rect.height) * 100;
    const nx = rubberbandPct(sess.origX + dxPct);
    const ny = rubberbandPct(sess.origY + dyPct);
    if (Math.hypot(e.clientX - sess.startX, e.clientY - sess.startY) > 3) {
      sess.moved = true;
    }
    // Zero React re-renders during TRACK phase: write directly to element style
    e.currentTarget.style.left = `${nx}%`;
    e.currentTarget.style.top = `${ny}%`;
  };

  const handleElementPointerUp = async (e: React.PointerEvent<HTMLElement>) => {
    const sess = dragSessionRef.current;
    if (!sess) return;
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }
    dragSessionRef.current = null;
    setDraggingId(null);

    if (!artboardRef.current || !sess.moved) return;
    const rect = artboardRef.current.getBoundingClientRect();
    const dxPct = ((e.clientX - sess.startX) / rect.width) * 100;
    const dyPct = ((e.clientY - sess.startY) / rect.height) * 100;
    const nx = Math.max(6, Math.min(94, sess.origX + dxPct));
    const ny = Math.max(6, Math.min(94, sess.origY + dyPct));

    if (sess.kind === 'doodle') {
      onUpdateDoodlePos?.(sess.id, nx, ny);
      return;
    }

    onUpdateStickerPos(sess.id, nx, ny);

    // Check SDF face-avoidance when dropped onto bottom group photo area
    const finalePhoto = allSelectedPhotos.find((p) => p.faceBoxes && p.faceBoxes.length > 0);
    if (!generatedBackground && finalePhoto && ny > 65) {
      try {
        const res = await fetch('/api/optimize_sticker', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            sticker: { x: nx / 100 - 0.11, y: (ny - 65) / 35, w: 0.22, h: 0.22 },
            faceBoxes: finalePhoto.faceBoxes,
          }),
        });
        if (res.ok) {
          const opt = await res.json();
          if (opt.intruded) {
            setFaceAlertPhotoId(finalePhoto.id);
            setTimeout(() => setFaceAlertPhotoId(null), 1200);
            onUpdateStickerPos(sess.id, opt.safePoint.x * 100 + 11, 78);
            onNotify('已自动避开人物面部');
          }
        }
      } catch {
        // keep current pos if backend offline
      }
    }
  };

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setSelectedPhotoId(null);
        setSelectedStickerId(null);
        setShowWhyId(null);
        setSelectedTextField(null);
        setIsEditingText(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const allSelectedPhotos = storyline.selectedPhotoIds
    .map((id) => project.photos.find((p) => p.id === id))
    .filter((p): p is PhotoItem => Boolean(p));

  // AI narrative-weight auto-keep / fold when spaciousMode is active (always keep locked/finale/hero)
  const maxVisible = spaciousMode && !expandFoldedByAi ? 4 : allSelectedPhotos.length;
  const selectedPhotos = allSelectedPhotos.slice(0, maxVisible);
  const aiFoldedCount = Math.max(0, allSelectedPhotos.length - selectedPhotos.length);

  const getRole = (p: PhotoItem): PhotoRole =>
    storyline.roleOverrides[p.id] || p.role;

  const shortenText = (text: string) => {
    const clean = text.replace(/，.*$/, '');
    return clean.length < text.length ? clean : text.slice(0, Math.max(8, Math.floor(text.length * 0.72)));
  };

  const colloquialText = (text: string) =>
    text.endsWith('～') ? text : text.replace(/[。！]$/, '') + '～';

  const getRelativePt = (e: React.PointerEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    return {
      x: ((e.clientX - rect.left) / rect.width) * 1000,
      y: ((e.clientY - rect.top) / rect.height) * 1000,
    };
  };

  const renderPolaroid = (photo: PhotoItem, idx: number, options?: { tape?: boolean; className?: string }) => {
    const uploader = TEAM_MEMBERS[photo.uploaderId];
    const isSelected = selectedPhotoId === photo.id;
    const isShowingWhy = showWhyId === photo.id;
    const caption = storyline.photoCaptions[photo.id] || photo.memberNote || photo.title;
    const hasCandidates = Boolean(photo.similarCandidateIds?.length);
    const tiltBase = POLAROID_TILTS[(idx + gachaSeed) % POLAROID_TILTS.length];
    const tilt = gachaSeed % 2 === 1 ? tiltBase * 0.4 : tiltBase;

    return (
      <motion.div
        key={photo.id}
        layout
        transition={{ type: 'spring', stiffness: 280, damping: 28 }}
        style={{ rotate: `${tilt}deg` }}
        className={`group relative flex flex-col ${options?.className || ''}`}
      >
        {/* Translucent Washi Tape Strip */}
        {options?.tape && (
          <div
            aria-hidden
            className="pointer-events-none absolute -top-2.5 left-1/2 z-10 h-5 w-20 -translate-x-1/2 -rotate-2 rounded-[2px] bg-[#E8E2D5]/80 shadow-sm ring-1 ring-black/[0.04]"
          />
        )}

        {/* Unified Context Menu Pill (Never jumps upward when Info is toggled) */}
        <AnimatePresence>
          {isSelected && (
            <motion.div
              initial={{ opacity: 0, y: 6, scale: 0.94, filter: 'blur(4px)' }}
              animate={{ opacity: 1, y: 0, scale: 1, filter: 'blur(0px)' }}
              exit={{ opacity: 0, y: 4, scale: 0.96, filter: 'blur(2px)' }}
              transition={{ type: 'spring', bounce: 0.08, duration: 0.24 }}
              onClick={(e) => e.stopPropagation()}
              style={{ rotate: `${-tilt}deg`, transformOrigin: 'bottom center' }}
              className="apple-popover absolute -top-12 left-1/2 z-40 -translate-x-1/2 rounded-full px-2 py-1"
            >
              <div className="flex items-center justify-center gap-0.5 whitespace-nowrap">
                <button
                  onClick={() => {
                    onOpenBrushCutout(photo);
                    setSelectedPhotoId(null);
                  }}
                  aria-label="画笔抠图"
                  className="apple-press inline-flex h-7 w-7 items-center justify-center rounded-full text-[#1C1917] hover:bg-black/[0.06]"
                >
                  <Scissors className="h-3.5 w-3.5" />
                </button>

                {hasCandidates && (
                  <button
                    onClick={() => {
                      onSwapCandidatePhoto(photo.id, photo.similarCandidateIds![0]);
                      setSelectedPhotoId(null);
                    }}
                    aria-label="替换视角"
                    className="apple-press inline-flex h-7 w-7 items-center justify-center rounded-full text-[#1C1917] hover:bg-black/[0.06]"
                  >
                    <ArrowLeftRight className="h-3.5 w-3.5" />
                  </button>
                )}

                <button
                  onClick={() => onToggleLockPhoto(photo.id)}
                  aria-label="锁定"
                  className={`apple-press inline-flex h-7 w-7 items-center justify-center rounded-full ${
                    photo.isLocked
                      ? 'bg-[#C86D51] text-white'
                      : 'text-[#1C1917] hover:bg-black/[0.06]'
                  }`}
                >
                  <Pin className="h-3.5 w-3.5" />
                </button>

                <button
                  onClick={() => {
                    const order: Array<'landscape' | 'square' | 'portrait'> = ['landscape', 'square', 'portrait'];
                    const next = order[(order.indexOf(photo.aspect) + 1) % order.length];
                    onChangePhotoAspect(photo.id, next);
                  }}
                  aria-label="切换比例"
                  className="apple-press inline-flex h-7 w-7 items-center justify-center rounded-full text-[#1C1917] hover:bg-black/[0.06]"
                >
                  <Square className="h-3.5 w-3.5" />
                </button>

                <button
                  onClick={() => setShowWhyId(isShowingWhy ? null : photo.id)}
                  aria-label="依据"
                  className={`apple-press inline-flex h-7 w-7 items-center justify-center rounded-full ${
                    isShowingWhy ? 'bg-[#1C1917] text-[#FAF8F5]' : 'text-[#78716C] hover:bg-black/[0.06]'
                  }`}
                >
                  <Info className="h-3.5 w-3.5" />
                </button>
              </div>

              <AnimatePresence>
                {isShowingWhy && (
                  <motion.div
                    initial={{ opacity: 0, scale: 0.94, y: -4, filter: 'blur(4px)' }}
                    animate={{ opacity: 1, scale: 1, y: 0, filter: 'blur(0px)' }}
                    exit={{ opacity: 0, scale: 0.96, y: -4, filter: 'blur(2px)' }}
                    transition={{ type: 'spring', bounce: 0.08, duration: 0.22 }}
                    style={{ transformOrigin: 'top center' }}
                    className="apple-popover absolute left-1/2 top-full z-50 mt-2 w-64 -translate-x-1/2 rounded-2xl p-3 text-[11px] leading-relaxed text-[#78716C]"
                  >
                    <p className="text-[#1C1917]">{photo.selectionReason}</p>
                    <p className="mt-1 text-[10px] opacity-75">
                      {uploader.name} · {photo.eventDate || '未识别'}
                    </p>
                  </motion.div>
                )}
              </AnimatePresence>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Polaroid Frame (iOS Photos Context Menu Lift Preview) */}
        <div
          onClick={(e) => {
            e.stopPropagation();
            setSelectedPhotoId(isSelected ? null : photo.id);
            setShowWhyId(null);
            setSelectedTextField(null);
          }}
          className={`relative cursor-pointer rounded-[6px] bg-white p-2.5 pb-4 ring-1 transition-all duration-200 ${
            isSelected
              ? 'z-30 scale-[1.035] shadow-[0_24px_48px_rgba(28,25,23,0.16)] ring-2 ring-[#C86D51]'
              : selectedPhotoId !== null
              ? 'opacity-75 saturate-[0.88] shadow-[0_8px_24px_rgba(28,25,23,0.06)] ring-black/[0.05]'
              : 'shadow-[0_8px_24px_rgba(28,25,23,0.07)] ring-black/[0.05] hover:shadow-[0_12px_28px_rgba(28,25,23,0.11)]'
          }`}
        >
          <div
            className={`relative overflow-hidden bg-zinc-100 ${
              photo.aspect === 'portrait'
                ? 'aspect-[3/4]'
                : photo.aspect === 'square'
                ? 'aspect-square'
                : 'aspect-[16/10]'
            }`}
          >
            <img src={photo.url} alt={photo.title} className="h-full w-full object-cover" />

            {/* SDF Face Red Zone flash when sticker intrudes */}
            {faceAlertPhotoId === photo.id &&
              photo.faceBoxes?.map((fb, fIdx) => (
                <div
                  key={fIdx}
                  style={{
                    left: `${fb.x * 100}%`,
                    top: `${fb.y * 100}%`,
                    width: `${fb.w * 100}%`,
                    height: `${fb.h * 100}%`,
                  }}
                  className="pointer-events-none absolute rounded-lg border-2 border-rose-500/80 bg-rose-500/15"
                />
              ))}

            {/* Hover-only Swap Arrow (when alternative angle exists) */}
            {hasCandidates && (
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onSwapCandidatePhoto(photo.id, photo.similarCandidateIds![0]);
                }}
                aria-label="切换视角"
                className="apple-glass-pill apple-press absolute bottom-2 right-2 flex h-7 w-7 items-center justify-center rounded-full text-[#1D1D1F] opacity-0 transition-opacity duration-200 group-hover:opacity-100"
              >
                <ArrowLeftRight className="h-3.5 w-3.5" />
              </button>
            )}
          </div>

          {/* Caption inside the polaroid bottom margin */}
          <div className="relative mt-2.5 px-0.5">
            <AnimatePresence>
              {selectedTextField === photo.id && !isEditingText && (
                <motion.div
                  initial={{ opacity: 0, y: 6, scale: 0.94, filter: 'blur(4px)' }}
                  animate={{ opacity: 1, y: 0, scale: 1, filter: 'blur(0px)' }}
                  exit={{ opacity: 0, y: 4, scale: 0.96, filter: 'blur(2px)' }}
                  transition={{ type: 'spring', bounce: 0, duration: 0.2 }}
                  style={{ transformOrigin: 'bottom left' }}
                  onClick={(e) => e.stopPropagation()}
                  className="apple-popover absolute -top-10 left-0 z-40 flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-1"
                >
                  <button
                    onClick={() => {
                      onUpdateText(photo.id, shortenText(caption));
                      setSelectedTextField(null);
                    }}
                    className="apple-press inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium text-[#18181B] hover:bg-black/[0.05]"
                  >
                    <Wand2 className="h-3 w-3" />
                    短一点
                  </button>
                  <button
                    onClick={() => {
                      onUpdateText(photo.id, colloquialText(caption));
                      setSelectedTextField(null);
                    }}
                    className="apple-press rounded-full px-2 py-0.5 text-[11px] font-medium text-[#18181B] hover:bg-black/[0.05]"
                  >
                    更口语
                  </button>
                  <button
                    onClick={() => {
                      setDraftText(caption);
                      setIsEditingText(true);
                    }}
                    className="apple-press inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium text-[#18181B] hover:bg-black/[0.05]"
                  >
                    <Pencil className="h-3 w-3" />
                    编辑
                  </button>
                  <button
                    onClick={() => {
                      onAddStyleSample(caption);
                      setSelectedTextField(null);
                    }}
                    className="apple-press inline-flex items-center gap-0.5 rounded-full px-2 py-0.5 text-[11px] font-medium text-zinc-600 hover:bg-black/[0.05]"
                  >
                    <BookmarkPlus className="h-3 w-3" />
                    存样本
                  </button>
                </motion.div>
              )}
            </AnimatePresence>

            {selectedTextField === photo.id && isEditingText ? (
              <div className="flex items-center gap-1.5" onClick={(e) => e.stopPropagation()}>
                <input
                  value={draftText}
                  onChange={(e) => setDraftText(e.target.value)}
                  className="flex-1 rounded border border-zinc-300 bg-white px-2 py-1 text-xs focus:outline-none"
                  autoFocus
                />
                <button
                  onClick={() => {
                    onUpdateText(photo.id, draftText);
                    setIsEditingText(false);
                    setSelectedTextField(null);
                  }}
                  className="rounded-full bg-[#18181B] p-1 text-white"
                >
                  <Check className="h-3 w-3" />
                </button>
              </div>
            ) : (
              <p
                onClick={(e) => {
                  e.stopPropagation();
                  setSelectedPhotoId(null);
                  setIsEditingText(false);
                  setSelectedTextField(selectedTextField === photo.id ? null : photo.id);
                }}
                className="cursor-text font-hand text-[13px] leading-snug text-zinc-700 hover:text-[#18181B]"
              >
                {caption.length > 24 && expandedNoteId !== photo.id
                  ? `${caption.slice(0, 22)}…`
                  : caption}
                {caption.length > 24 && (
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      setExpandedNoteId(expandedNoteId === photo.id ? null : photo.id);
                    }}
                    className="ml-1.5 rounded bg-zinc-100 px-1.5 py-0.5 text-[10px] font-sans text-zinc-500 hover:text-[#18181B]"
                  >
                    {expandedNoteId === photo.id ? '收起' : '原话'}
                  </button>
                )}
              </p>
            )}
          </div>
        </div>
      </motion.div>
    );
  };

  return (
    <div
      onClick={() => {
        setSelectedPhotoId(null);
        setSelectedStickerId(null);
        setShowWhyId(null);
        setSelectedTextField(null);
        setIsEditingText(false);
      }}
      className="flex min-h-[calc(100vh-56px)] w-full flex-col items-center justify-start px-4 pb-32 pt-8"
    >
      {/* Spatial PLOG Dot-Grid Journal Artboard with subtle 3D parallax */}
      <motion.div
        ref={artboardRef}
        layout
        onMouseMove={(e) => {
          const rect = e.currentTarget.getBoundingClientRect();
          setParallax({
            x: (e.clientX - rect.left) / rect.width - 0.5,
            y: (e.clientY - rect.top) / rect.height - 0.5,
          });
        }}
        onMouseLeave={() => setParallax({ x: 0, y: 0 })}
        style={{
          backgroundImage: generatedBackground ? undefined : 'radial-gradient(rgba(24,24,27,0.08) 1px, transparent 1px)',
          aspectRatio: generatedBackground ? '3 / 4' : undefined,
          backgroundSize: '20px 20px',
        }}
        className={`relative w-full max-w-[680px] rounded-[16px] border border-black/[0.06] bg-[#FCFCFA] shadow-[0_16px_48px_rgba(24,24,27,0.06)] transition-all ${
          generatedBackground ? 'merged-generated-board p-0' : spaciousMode ? 'p-10 sm:p-14' : 'p-7 sm:p-10'
        }`}
      >
        {/* SVG Filter for True Irregular Die-Cut White Sticker Outline */}
        <svg className="pointer-events-none absolute h-0 w-0" aria-hidden>
          <defs>
            <filter id="sticker-diecut" x="-25%" y="-25%" width="150%" height="150%">
              <feMorphology in="SourceAlpha" result="DILATED" operator="dilate" radius="4.5" />
              <feFlood floodColor="#FFFFFF" floodOpacity="1" result="WHITE" />
              <feComposite in="WHITE" in2="DILATED" operator="in" result="OUTLINE" />
              <feDropShadow dx="0" dy="5" stdDeviation="4" floodColor="#18181B" floodOpacity="0.18" />
              <feMerge>
                <feMergeNode in="OUTLINE" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>
        </svg>
        {generatedBackground && <img data-merged-preview src={generatedBackground} alt="V6.1 AI 生成手账" className="absolute inset-0 h-full w-full rounded-[16px] object-contain" />}
        {!generatedBackground && <>
        {/* Clean Title Area */}
        <header className="mb-8 border-b border-black/[0.06] pb-5">
          {selectedTextField === 'title' && isEditingText ? (
            <div className="flex items-center gap-2" onClick={(e) => e.stopPropagation()}>
              <input
                value={draftText}
                onChange={(e) => setDraftText(e.target.value)}
                className="flex-1 rounded-lg border border-zinc-300 px-3 py-1.5 font-serif text-2xl font-bold focus:outline-none"
                autoFocus
              />
              <button
                onClick={() => {
                  onUpdateText('title', draftText);
                  setIsEditingText(false);
                  setSelectedTextField(null);
                }}
                className="rounded-full bg-[#18181B] px-3 py-1.5 text-xs font-medium text-white"
              >
                保存
              </button>
            </div>
          ) : (
            <h1
              onClick={(e) => {
                e.stopPropagation();
                setDraftText(storyline.generatedTitle);
                setSelectedTextField('title');
                setIsEditingText(true);
              }}
              className="cursor-text font-serif text-2xl font-semibold tracking-tight text-[#18181B] sm:text-[28px]"
            >
              {storyline.generatedTitle}
            </h1>
          )}

          {selectedTextField === 'subtitle' && isEditingText ? (
            <div className="mt-2 flex items-center gap-2" onClick={(e) => e.stopPropagation()}>
              <input
                value={draftText}
                onChange={(e) => setDraftText(e.target.value)}
                className="flex-1 rounded-lg border border-zinc-300 px-3 py-1 text-sm focus:outline-none"
                autoFocus
              />
              <button
                onClick={() => {
                  onUpdateText('subtitle', draftText);
                  setIsEditingText(false);
                  setSelectedTextField(null);
                }}
                className="rounded-full bg-[#18181B] px-3 py-1 text-xs text-white"
              >
                保存
              </button>
            </div>
          ) : (
            <p
              onClick={(e) => {
                e.stopPropagation();
                setDraftText(storyline.generatedSubtitle);
                setSelectedTextField('subtitle');
                setIsEditingText(true);
              }}
              className="mt-2 cursor-text text-[14px] leading-relaxed text-zinc-500"
            >
              {storyline.generatedSubtitle}
            </p>
          )}
        </header>

        {/* 5 Spatial Collage Layouts */}
        <div className={spaciousMode ? 'space-y-10' : 'space-y-7'}>
          {storyline.layoutOrg === 'process_flow' && (
            <>
              {selectedPhotos[0] && renderPolaroid(selectedPhotos[0], 0, { tape: true })}
              <div className={`grid grid-cols-12 items-start ${spaciousMode ? 'gap-7' : 'gap-5'}`}>
                {selectedPhotos[1] && (
                  <div className="col-span-6">{renderPolaroid(selectedPhotos[1], 1)}</div>
                )}
                {selectedPhotos[2] && (
                  <div className="col-span-6 mt-6">{renderPolaroid(selectedPhotos[2], 2)}</div>
                )}
              </div>
              <div className={`grid grid-cols-12 items-center ${spaciousMode ? 'gap-7' : 'gap-5'}`}>
                {selectedPhotos[3] && (
                  <div className="col-span-5">{renderPolaroid(selectedPhotos[3], 3)}</div>
                )}
                {selectedPhotos[4] && (
                  <div className="col-span-7">{renderPolaroid(selectedPhotos[4], 4, { tape: true })}</div>
                )}
              </div>
            </>
          )}

          {storyline.layoutOrg === 'before_after' && (
            <>
              {selectedPhotos[0] && renderPolaroid(selectedPhotos[0], 0, { tape: true })}
              <div className="grid grid-cols-2 gap-6 rounded-xl bg-zinc-100/70 p-4">
                {selectedPhotos[1] && renderPolaroid(selectedPhotos[1], 1)}
                {selectedPhotos[2] && renderPolaroid(selectedPhotos[2], 2)}
              </div>
              {selectedPhotos[3] && renderPolaroid(selectedPhotos[3], 3, { tape: true })}
            </>
          )}

          {storyline.layoutOrg === 'multi_view' && (
            <>
              {selectedPhotos[0] && renderPolaroid(selectedPhotos[0], 0, { tape: true })}
              <div className="grid grid-cols-12 gap-5">
                {selectedPhotos[1] && (
                  <div className="col-span-6">{renderPolaroid(selectedPhotos[1], 1)}</div>
                )}
                {selectedPhotos[2] && (
                  <div className="col-span-6 mt-8">{renderPolaroid(selectedPhotos[2], 2)}</div>
                )}
              </div>
              {selectedPhotos[3] && renderPolaroid(selectedPhotos[3], 3, { tape: true })}
            </>
          )}

          {storyline.layoutOrg === 'route_map' && (
            <div className="relative space-y-8 pl-6">
              <div className="absolute bottom-8 left-2.5 top-4 w-px border-l border-dashed border-zinc-300" />
              {selectedPhotos.map((p, idx) => (
                <div key={p.id} className="relative">
                  <span className="absolute -left-[19px] top-4 h-2.5 w-2.5 rounded-full bg-[#18181B] ring-4 ring-[#FCFCFA]" />
                  {renderPolaroid(p, idx, { tape: idx === 0 })}
                </div>
              ))}
            </div>
          )}

          {storyline.layoutOrg === 'collection_grid' && (
            <div className={`grid grid-cols-2 ${spaciousMode ? 'gap-8' : 'gap-5'}`}>
              {selectedPhotos.map((p, idx) => (
                <div key={p.id} className={idx === 0 ? 'col-span-2' : ''}>
                  {renderPolaroid(p, idx, { tape: idx === 0 })}
                </div>
              ))}
            </div>
          )}
        </div>

        {/* AI Narrative-Weight Auto-Fold Strip */}
        {aiFoldedCount > 0 && (
          <div className="mt-5 flex items-center justify-between rounded-lg bg-[#F7F7F5] px-3.5 py-2 text-[11px] text-zinc-500">
            <span>AI 已按叙事权重保留 {selectedPhotos.length} 张核心图，自动收纳 {aiFoldedCount} 张次要视角</span>
            <button
              onClick={(e) => {
                e.stopPropagation();
                setExpandFoldedByAi(true);
              }}
              className="font-medium text-[#18181B] underline underline-offset-4"
            >
              展开全部
            </button>
          </div>
        )}

        {/* Ambient Non-Blocking Co-Creation Prompts */}
        {project.id === 'proj_market' && (
          <div className="mt-7 flex flex-wrap items-center justify-end gap-2">
            {!hasAddedBtsSticker && onAddBtsSticker && (
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onAddBtsSticker();
                }}
                className="apple-press inline-flex items-center gap-1.5 rounded-full border border-black/[0.08] bg-white/90 px-3 py-1 text-[11px] font-medium text-[#86868B] shadow-xs hover:text-[#1D1D1F]"
              >
                <span className="h-1.5 w-1.5 rounded-full bg-[#C86D51]" />
                + 幕后贴纸
              </button>
            )}

            {!hasGrownCandidNode && onGrowCandidNode && (
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onGrowCandidNode();
                }}
                className="apple-press inline-flex items-center gap-1.5 rounded-full border border-dashed border-black/[0.14] bg-black/[0.02] px-3 py-1 text-[11px] font-medium text-[#86868B] hover:text-[#1D1D1F]"
              >
                + 掌镜视角
              </button>
            )}
          </div>
        )}

        </>}

        {/* Independent Draggable Die-Cut Stickers (Zero-Latency 1:1 Pointer Capture + Rubber-Band + Pickup Elevation) */}
        {project.stickers.map((stk) => {
          const isStkSelected = selectedStickerId === stk.id;
          const isDraggingThis = draggingId === stk.id;
          const baseScale = stk.scale || 1;
          const activeScale = isDraggingThis ? baseScale * 1.06 : baseScale;
          return (
            <div
              key={stk.id}
              data-journal-sticker={stk.id}
              onPointerDown={(e) => {
                e.stopPropagation();
                e.preventDefault();
                e.currentTarget.setPointerCapture(e.pointerId);
                setSelectedStickerId(stk.id);
                setSelectedPhotoId(null);
                setDraggingId(stk.id);
                dragSessionRef.current = {
                  kind: 'sticker',
                  id: stk.id,
                  startX: e.clientX,
                  startY: e.clientY,
                  origX: stk.x,
                  origY: stk.y,
                  moved: false,
                };
              }}
              onPointerMove={handleElementPointerMove}
              onPointerUp={handleElementPointerUp}
              onPointerCancel={handleElementPointerUp}
              style={{
                left: `${stk.x}%`,
                top: `${stk.y}%`,
                transform: `translate(-50%, -50%) translate3d(${isDraggingThis ? 0 : parallax.x * 12}px, ${isDraggingThis ? -3 : parallax.y * 12}px, 0) rotate(${stk.rotation}deg) scale(${activeScale})`,
                transition: isDraggingThis
                  ? 'transform 140ms cubic-bezier(0.23, 1, 0.32, 1)'
                  : 'left 380ms cubic-bezier(0.23, 1, 0.32, 1), top 380ms cubic-bezier(0.23, 1, 0.32, 1), transform 220ms cubic-bezier(0.23, 1, 0.32, 1)',
              }}
              className="group/stk absolute z-20 w-28 touch-none cursor-grab select-none active:cursor-grabbing sm:w-32"
            >
              {/* Sticker Contextual Toolbar (Origin-Aware Materialize) */}
              <AnimatePresence>
                {isStkSelected && !isDraggingThis && (
                  <motion.div
                    initial={{ opacity: 0, y: 6, scale: 0.94, filter: 'blur(4px)' }}
                    animate={{ opacity: 1, y: 0, scale: 1, filter: 'blur(0px)' }}
                    exit={{ opacity: 0, y: 4, scale: 0.96, filter: 'blur(2px)' }}
                    transition={{ type: 'spring', bounce: 0, duration: 0.2 }}
                    onPointerDown={(e) => e.stopPropagation()}
                    onClick={(e) => e.stopPropagation()}
                    style={{ rotate: `${-stk.rotation}deg`, transformOrigin: 'bottom center' }}
                    className="apple-popover absolute -top-11 left-1/2 z-40 flex -translate-x-1/2 items-center gap-0.5 whitespace-nowrap rounded-full px-2 py-1"
                  >
                    <button
                      onClick={() => onUpdateStickerProps(stk.id, { scale: Math.min(1.6, baseScale + 0.15) })}
                      className="apple-press rounded-full p-1 text-zinc-700 hover:bg-black/[0.05]"
                      title="放大"
                    >
                      <ZoomIn className="h-3.5 w-3.5" />
                    </button>
                    <button
                      onClick={() => onUpdateStickerProps(stk.id, { scale: Math.max(0.6, baseScale - 0.15) })}
                      className="apple-press rounded-full p-1 text-zinc-700 hover:bg-black/[0.05]"
                      title="缩小"
                    >
                      <ZoomOut className="h-3.5 w-3.5" />
                    </button>
                    <button
                      onClick={() => onUpdateStickerProps(stk.id, { rotation: (stk.rotation || 0) + 15 })}
                      className="apple-press rounded-full p-1 text-zinc-700 hover:bg-black/[0.05]"
                      title="旋转"
                    >
                      <RotateCw className="h-3.5 w-3.5" />
                    </button>
                    <button
                      onClick={() => onUpdateStickerProps(stk.id, { hasBorder: !stk.hasBorder })}
                      className={`apple-press rounded-full p-1 ${stk.hasBorder ? 'bg-black/[0.08] text-[#18181B]' : 'text-zinc-500 hover:bg-black/[0.05]'}`}
                      title="切换模切白边"
                    >
                      <Square className="h-3.5 w-3.5" />
                    </button>
                    <button
                      onClick={() => onUpdateStickerProps(stk.id, { isLocked: !stk.isLocked })}
                      className={`apple-press rounded-full p-1 ${stk.isLocked ? 'bg-[#18181B] text-white' : 'text-zinc-500 hover:bg-black/[0.05]'}`}
                      title="锁定"
                    >
                      <Pin className="h-3.5 w-3.5" />
                    </button>
                    <button
                      onClick={() => {
                        onDeleteSticker(stk.id);
                        setSelectedStickerId(null);
                      }}
                      className="apple-press rounded-full p-1 text-zinc-500 hover:bg-black/[0.05] hover:text-rose-600"
                      title="删除"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </motion.div>
                )}
              </AnimatePresence>

              <div className="relative overflow-hidden rounded-lg">
                <img
                  src={stk.imageUrl}
                  alt={stk.label}
                  style={{
                    filter: stk.hasBorder
                      ? 'url(#sticker-diecut)'
                      : isDraggingThis
                      ? 'drop-shadow(0 16px 26px rgba(24,24,27,0.28))'
                      : 'drop-shadow(0 6px 14px rgba(24,24,27,0.18))',
                  }}
                  className={`pointer-events-none h-auto w-full object-contain ${
                    isStkSelected ? 'ring-2 ring-[#C86D51]/75 rounded-lg' : ''
                  }`}
                />
                {isStkSelected && (
                  <span
                    aria-hidden
                    className="apple-shimmer-sweep pointer-events-none absolute inset-y-0 left-0 w-1/2 bg-gradient-to-r from-transparent via-white/75 to-transparent"
                  />
                )}
              </div>
            </div>
          );
        })}

        {/* Pure Vector SVG Doodles (1:1 Pointer Capture Drag, 0 Emoji) */}
        {storyline.doodles.map((d) => {
          const isDraggingDoodle = draggingId === d.id;
          return (
          <div
            key={d.id}
            data-journal-doodle={d.id}
            onPointerDown={(e) => {
              e.stopPropagation();
              e.preventDefault();
              e.currentTarget.setPointerCapture(e.pointerId);
              setDraggingId(d.id);
              dragSessionRef.current = {
                kind: 'doodle',
                id: d.id,
                startX: e.clientX,
                startY: e.clientY,
                origX: d.x,
                origY: d.y,
                moved: false,
              };
            }}
            onPointerMove={handleElementPointerMove}
            onPointerUp={handleElementPointerUp}
            onPointerCancel={handleElementPointerUp}
            style={{
              left: `${d.x}%`,
              top: `${d.y}%`,
              transform: `translate(-50%, -50%) rotate(${d.rotation}deg) scale(${isDraggingDoodle ? 1.08 : 1})`,
              transition: isDraggingDoodle
                ? 'transform 140ms cubic-bezier(0.23, 1, 0.32, 1)'
                : 'left 320ms cubic-bezier(0.23, 1, 0.32, 1), top 320ms cubic-bezier(0.23, 1, 0.32, 1), transform 180ms cubic-bezier(0.23, 1, 0.32, 1)',
            }}
            className="group/dd absolute z-20 touch-none cursor-grab select-none active:cursor-grabbing"
          >
            {d.type === 'curved_arrow' && (
              <svg viewBox="0 0 80 60" className="h-12 w-16 overflow-visible">
                <motion.path
                  d="M8 44 Q38 8 68 24 M58 14 L70 25 L56 33"
                  fill="none"
                  stroke={d.color}
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeDasharray="160"
                  initial={{ strokeDashoffset: 160 }}
                  animate={{ strokeDashoffset: 0 }}
                  transition={{ duration: 0.9 }}
                />
              </svg>
            )}
            {d.type === 'stamp_done' && (
              <svg viewBox="0 0 72 72" className="h-14 w-14 overflow-visible opacity-75">
                <circle cx="36" cy="36" r="28" fill="none" stroke={d.color} strokeWidth="1.5" strokeDasharray="4 3" />
                <text x="36" y="40" textAnchor="middle" fill={d.color} fontSize="11" fontWeight="500">
                  完成
                </text>
              </svg>
            )}
            {d.type === 'brush_icon' && (
              <svg viewBox="0 0 48 48" className="h-9 w-9 overflow-visible opacity-70">
                <path
                  d="M10 38 L28 14 M24 12 L34 20 M8 40 Q14 36 16 30"
                  fill="none"
                  stroke={d.color}
                  strokeWidth="2"
                  strokeLinecap="round"
                />
              </svg>
            )}
            {d.type === 'rain_drop' && (
              <svg viewBox="0 0 48 48" className="h-9 w-9 overflow-visible opacity-70">
                <path
                  d="M14 10 L10 24 M26 14 L22 28 M36 8 L32 22"
                  fill="none"
                  stroke={d.color}
                  strokeWidth="2"
                  strokeLinecap="round"
                />
              </svg>
            )}
            {d.type === 'sparkle' && (
              <svg viewBox="0 0 40 40" className="h-7 w-7 overflow-visible opacity-75">
                <path
                  d="M20 4 Q21 19 36 20 Q21 21 20 36 Q19 21 4 20 Q19 19 20 4 Z"
                  fill="none"
                  stroke={d.color}
                  strokeWidth="1.8"
                />
              </svg>
            )}
            {d.type === 'custom_figure' && (
              <div className="flex flex-col items-center">
                <svg viewBox="0 0 64 64" className="h-12 w-12 overflow-visible opacity-85">
                  <circle cx="32" cy="18" r="8" fill="none" stroke={d.color} strokeWidth="2" />
                  <path d="M20 48 C20 32, 44 32, 44 48" fill="none" stroke={d.color} strokeWidth="2" strokeLinecap="round" />
                  <path d="M22 36 L32 42 L42 36" fill="none" stroke={d.color} strokeWidth="2" strokeLinecap="round" />
                  <circle cx="32" cy="45" r="4" fill="#E07A5F" opacity="0.85" />
                </svg>
                <span className="mt-0.5 whitespace-nowrap rounded bg-white/85 px-1.5 py-0.5 text-[10px] text-zinc-600 shadow-2xs">
                  {d.label}
                </span>
              </div>
            )}
            <button
              onClick={(e) => {
                e.stopPropagation();
                onDeleteDoodle(d.id);
              }}
              className="absolute -right-2 -top-2 hidden rounded-full bg-[#18181B] p-0.5 text-white group-hover/dd:block"
            >
              <Trash2 className="h-2.5 w-2.5" />
            </button>
          </div>
          );
        })}

        {/* Freehand Pen Overlay */}
        <svg
          viewBox="0 0 1000 1000"
          preserveAspectRatio="none"
          onPointerDown={(e) => {
            if (!penActive) return;
            const pt = getRelativePt(e);
            setCurrentStroke({
              id: `str-${Date.now()}`,
              color: penColor,
              width: 4,
              points: [pt],
            });
          }}
          onPointerMove={(e) => {
            if (!penActive || !currentStroke) return;
            const pt = getRelativePt(e);
            setCurrentStroke((prev) =>
              prev ? { ...prev, points: [...prev.points, pt] } : null
            );
          }}
          onPointerUp={() => {
            if (currentStroke && currentStroke.points.length > 1) {
              onAddStroke(currentStroke);
            }
            setCurrentStroke(null);
          }}
          className={`absolute inset-0 z-30 h-full w-full rounded-[16px] ${
            penActive ? 'pointer-events-auto cursor-crosshair touch-none' : 'pointer-events-none'
          }`}
        >
          {[...strokes, ...(currentStroke ? [currentStroke] : [])].map((s) => (
            <polyline
              key={s.id}
              fill="none"
              stroke={s.color}
              strokeWidth={s.width}
              strokeLinecap="round"
              strokeLinejoin="round"
              points={s.points.map((p) => `${p.x},${p.y}`).join(' ')}
            />
          ))}
        </svg>
      </motion.div>
    </div>
  );
};
