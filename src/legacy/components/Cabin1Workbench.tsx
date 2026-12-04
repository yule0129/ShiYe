import React, { useMemo, useRef, useState } from 'react';
import { motion, AnimatePresence, LayoutGroup } from 'framer-motion';
import {
  Sparkles,
  ArrowRight,
  ArrowLeftRight,
  Check,
  X,
  Layers,
  RotateCcw,
  Disc3,
  Scissors,
  Star,
} from 'lucide-react';
import { PhotoItem, RecordProject, StorylineOption } from '../types/shiye';
import { TEAM_MEMBERS } from '../data/mock_activity';
import { AppleAlbumCarousel, AppleAddPhotoCascade } from './AppleAlbumCarouselModal';

interface Cabin1WorkbenchProps {
  project: RecordProject;
  storyline: StorylineOption;
  onUploadRealPhoto: (file: File) => Promise<void>;
  onSimulateCapture: () => void;
  onRunRestoreInference: () => Promise<void>;
  onAnswerDoubt: (status: 'confirmed_same' | 'confirmed_different' | 'skipped') => void;
  onGoToCabin2: () => void;
  onSelectForJournal: (photoId: string) => void;
  onSetHeroPhoto: (photoId: string) => void;
  onOpenBrushCutout: (photo: PhotoItem) => void;
  lastPixelReport: string | null;
}

const MOMENT_GROUPS = ['到达现场', '挑选材料', '一起制作', '完成合照'] as const;

export const Cabin1Workbench: React.FC<Cabin1WorkbenchProps> = ({
  project,
  storyline,
  onUploadRealPhoto,
  onSimulateCapture,
  onRunRestoreInference,
  onAnswerDoubt,
  onGoToCabin2,
  onSelectForJournal,
  onSetHeroPhoto,
  onOpenBrushCutout,
  lastPixelReport,
}) => {
  const [isGrouped, setIsGrouped] = useState(false);
  const [expandedGroup, setExpandedGroup] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<'magnet' | 'album'>('magnet');
  const [stackTopOffsets, setStackTopOffsets] = useState<Record<string, number>>({});
  const [quickLookPhoto, setQuickLookPhoto] = useState<PhotoItem | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  // Group photos by moment stack
  const photosByGroup = useMemo(() => {
    const map: Record<string, PhotoItem[]> = {};
    MOMENT_GROUPS.forEach((g) => {
      map[g] = [];
    });
    project.photos.forEach((p) => {
      if (!map[p.groupName]) map[p.groupName] = [];
      map[p.groupName].push(p);
    });
    return map;
  }, [project.photos]);

  const handleToggleGather = () => {
    if (!isGrouped) {
      setIsGrouped(true);
      setExpandedGroup(null);
      onRunRestoreInference();
    } else {
      setIsGrouped(false);
      setExpandedGroup(null);
    }
  };

  // Live member appearance stats
  const totalPhotos = project.photos.length;
  const xiaoxiaCount = project.photos.filter(
    (p) => p.uploaderId !== 'user_a' && p.groupName === '完成合照'
  ).length;
  const xiaoxiaRate = Math.round((xiaoxiaCount / Math.max(1, totalPhotos)) * 100);

  return (
    <div className="mx-auto max-w-[1200px] px-6 py-8">
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
        {/* Left/Main (8 cols): Apple Photos Contact-Sheet <-> Moment Stacks */}
        <div className="space-y-5 lg:col-span-8">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h1 className="font-serif text-2xl font-semibold tracking-tight text-[#1C1917]">
                {viewMode === 'album' ? '相片集' : isGrouped ? '时刻归拢' : '现场碎片'}
              </h1>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {viewMode === 'album' ? (
                <button
                  onClick={() => setViewMode('magnet')}
                  className="apple-press inline-flex items-center gap-1.5 rounded-full bg-black/[0.06] px-3.5 py-1.5 text-xs font-medium text-[#1C1917] hover:bg-black/[0.10]"
                >
                  <X className="h-3.5 w-3.5" />
                  <span>返回现场</span>
                </button>
              ) : isGrouped ? (
                <>
                  <button
                    onClick={handleToggleGather}
                    aria-label="散开碎片"
                    title="散开碎片"
                    className="apple-press inline-flex h-8 w-8 items-center justify-center rounded-full bg-black/[0.05] text-[#1C1917] hover:bg-black/[0.09]"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={onGoToCabin2}
                    className="apple-press inline-flex items-center gap-1.5 rounded-full bg-[#1C1917] px-4 py-1.5 text-xs font-medium text-[#FAF8F5] shadow-xs hover:bg-[#292524]"
                  >
                    <span>生成手账</span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                </>
              ) : (
                <button
                  onClick={handleToggleGather}
                  className="apple-press inline-flex items-center gap-1.5 rounded-full bg-[#1C1917] px-4 py-1.5 text-xs font-medium text-[#FAF8F5] shadow-xs hover:bg-[#292524]"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  <span>智能归拢</span>
                </button>
              )}
            </div>
          </div>

          {viewMode === 'album' ? (
            <div className="rounded-[22px] bg-white p-5 shadow-[0_1px_3px_rgba(0,0,0,0.05),0_14px_40px_rgba(0,0,0,0.05)]">
              <AppleAlbumCarousel
                photos={project.photos}
                storyline={storyline}
                onSelectForJournal={onSelectForJournal}
                onSetHeroPhoto={onSetHeroPhoto}
                onOpenBrushCutout={onOpenBrushCutout}
                compact
              />
            </div>
          ) : (
            <LayoutGroup id="cabin1-photos-group">
              {!isGrouped ? (
                /* MODE 1: Apple Photos Organic Contact-Sheet Desk */
                <div className="rounded-[22px] bg-white p-5 shadow-[0_1px_3px_rgba(0,0,0,0.05),0_14px_40px_rgba(0,0,0,0.05)]">
                  <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
                    {project.photos.map((photo, idx) => {
                      const member = TEAM_MEMBERS[photo.uploaderId];
                      const inJournal = storyline.selectedPhotoIds.includes(photo.id);
                      const tilt = ((idx % 5) - 2) * 1.1;

                      return (
                        <motion.div
                          key={photo.id}
                          layoutId={`cabin1-photo-${photo.id}`}
                          transition={{ type: 'spring', bounce: 0.08, duration: 0.5 }}
                          whileHover={{ y: -3, rotate: 0, scale: 1.015 }}
                          whileTap={{ scale: 0.97 }}
                          style={{ rotate: tilt }}
                          onClick={() => setQuickLookPhoto(photo)}
                          className="group relative cursor-pointer overflow-hidden rounded-[14px] bg-[#FBF9F5] p-1.5 shadow-[0_1px_2px_rgba(0,0,0,0.04),0_8px_24px_rgba(0,0,0,0.06)] ring-1 ring-black/[0.05]"
                        >
                          <div className="relative aspect-[4/3] w-full overflow-hidden rounded-[10px] bg-stone-100">
                            <img
                              src={photo.url}
                              alt={photo.title}
                              className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                            />
                            {/* Minimal iOS Glass Uploader Pill */}
                            <span className="apple-glass-pill absolute left-2 top-2 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium text-[#1C1917]">
                              <span
                                className="h-1.5 w-1.5 rounded-full"
                                style={{ backgroundColor: member.avatarColor }}
                              />
                              {member.name}
                            </span>

                            {inJournal && (
                              <span className="absolute right-2 top-2 flex h-5 w-5 items-center justify-center rounded-full bg-[#C86D51] text-white shadow-xs">
                                <Check className="h-3 w-3 stroke-[2.5]" />
                              </span>
                            )}
                          </div>
                          <div className="mt-1.5 flex items-center justify-between px-1 pb-0.5">
                            <span className="truncate text-[11px] font-medium text-[#1C1917]">
                              {photo.title}
                            </span>
                            <span className="shrink-0 text-[10px] text-[#78716C]">
                              {photo.eventDate?.split(' ')[1] || ''}
                            </span>
                          </div>
                        </motion.div>
                      );
                    })}
                  </div>
                </div>
              ) : (
                /* MODE 2: 4 Apple Photos Moment Collections (matchedGeometryEffect FLIP) */
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  {Object.entries(photosByGroup).map(([groupName, groupPhotos]) => {
                    if (groupPhotos.length === 0) return null;
                    const shift = stackTopOffsets[groupName] || 0;
                    const orderedGroup = groupPhotos.map(
                      (_, i) => groupPhotos[(i + shift) % groupPhotos.length]
                    );
                    const isExpanded = expandedGroup === groupName;

                    return (
                      <motion.div
                        layout
                        key={groupName}
                        transition={{ type: 'spring', bounce: 0.06, duration: 0.44 }}
                        className={`rounded-[22px] bg-white p-5 shadow-[0_1px_3px_rgba(0,0,0,0.05),0_14px_40px_rgba(0,0,0,0.05)] ${
                          isExpanded ? 'md:col-span-2' : ''
                        }`}
                      >
                        <div className="mb-3.5 flex items-center justify-between">
                          <div className="flex items-center gap-2">
                            <h3 className="text-[15px] font-semibold tracking-tight text-[#1C1917]">
                              {groupName}
                            </h3>
                            <span className="tabular-nums rounded-full bg-black/[0.05] px-2 py-0.5 text-[11px] font-medium text-[#78716C]">
                              {groupPhotos.length} 张
                            </span>
                          </div>
                          <div className="flex items-center gap-1.5">
                            {groupPhotos.length > 1 && (
                              <button
                                onClick={() =>
                                  setStackTopOffsets((prev) => ({
                                    ...prev,
                                    [groupName]: (prev[groupName] || 0) + 1,
                                  }))
                                }
                                aria-label="切换叠放封面"
                                className="apple-press flex h-7 w-7 items-center justify-center rounded-full bg-black/[0.05] text-[#1C1917] hover:bg-black/[0.09]"
                              >
                                <ArrowLeftRight className="h-3.5 w-3.5" />
                              </button>
                            )}
                            <button
                              onClick={() =>
                                setExpandedGroup((prev) =>
                                  prev === groupName ? null : groupName
                                )
                              }
                              className="apple-press rounded-full bg-black/[0.05] px-2.5 py-1 text-[11px] font-medium text-[#1C1917] hover:bg-black/[0.09]"
                            >
                              {isExpanded ? '收起' : '展开'}
                            </button>
                          </div>
                        </div>

                        {isExpanded ? (
                          /* Expanded Apple Photos Burst / Filmstrip inside the Moment Card */
                          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
                            {orderedGroup.map((photo) => {
                              const member = TEAM_MEMBERS[photo.uploaderId];
                              const inJournal = storyline.selectedPhotoIds.includes(photo.id);
                              return (
                                <motion.div
                                  key={photo.id}
                                  layoutId={`cabin1-photo-${photo.id}`}
                                  transition={{ type: 'spring', bounce: 0.08, duration: 0.45 }}
                                  onClick={() => setQuickLookPhoto(photo)}
                                  className="group cursor-pointer overflow-hidden rounded-[12px] bg-[#FBF9F5] p-1.5 ring-1 ring-black/[0.06] hover:shadow-md"
                                >
                                  <div className="relative aspect-[4/3] overflow-hidden rounded-[8px] bg-stone-100">
                                    <img
                                      src={photo.url}
                                      alt={photo.title}
                                      className="h-full w-full object-cover"
                                    />
                                    <span
                                      className="absolute left-1.5 top-1.5 h-2 w-2 rounded-full ring-1 ring-white"
                                      style={{ backgroundColor: member.avatarColor }}
                                    />
                                    {inJournal && (
                                      <span className="absolute right-1.5 top-1.5 flex h-4 w-4 items-center justify-center rounded-full bg-[#C86D51] text-white">
                                        <Check className="h-2.5 w-2.5 stroke-[2.5]" />
                                      </span>
                                    )}
                                  </div>
                                  <div className="mt-1 truncate px-0.5 text-[11px] font-medium text-[#1C1917]">
                                    {photo.title}
                                  </div>
                                </motion.div>
                              );
                            })}
                          </div>
                        ) : (
                          /* Tactile 3D Overlapping Moment Stack */
                          <div
                            onClick={() => setExpandedGroup(groupName)}
                            className="relative flex h-48 cursor-pointer items-center justify-center"
                          >
                            {orderedGroup
                              .slice(0, 3)
                              .reverse()
                              .map((photo, revIdx, arr) => {
                                const stackIdx = arr.length - 1 - revIdx; // 0 = top
                                const isTop = stackIdx === 0;
                                const rot = isTop ? 0 : stackIdx === 1 ? -4.5 : 4.5;
                                const offsetX = isTop ? 0 : stackIdx === 1 ? -14 : 14;
                                const offsetY = isTop ? 0 : stackIdx * 4;
                                const scale = isTop ? 1 : 0.94 - stackIdx * 0.03;
                                const member = TEAM_MEMBERS[photo.uploaderId];

                                return (
                                  <motion.div
                                    key={photo.id}
                                    layoutId={`cabin1-photo-${photo.id}`}
                                    transition={{ type: 'spring', bounce: 0.1, duration: 0.5 }}
                                    style={{
                                      zIndex: 20 - stackIdx,
                                      x: offsetX,
                                      y: offsetY,
                                      rotate: rot,
                                      scale,
                                    }}
                                    className="absolute w-64 overflow-hidden rounded-[14px] bg-white p-1.5 shadow-[0_4px_16px_rgba(28,25,23,0.10)] ring-1 ring-black/[0.06]"
                                  >
                                    <div className="relative aspect-[16/10] w-full overflow-hidden rounded-[10px] bg-stone-100">
                                      <img
                                        src={photo.url}
                                        alt={photo.title}
                                        className="h-full w-full object-cover"
                                      />
                                      {isTop && (
                                        <>
                                          <span className="apple-glass-pill absolute left-2 top-2 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium text-[#1C1917]">
                                            <span
                                              className="h-1.5 w-1.5 rounded-full"
                                              style={{ backgroundColor: member.avatarColor }}
                                            />
                                            {member.name}
                                          </span>
                                          {photo.redundantFoldedCount && (
                                            <span className="absolute bottom-2 right-2 inline-flex items-center gap-0.5 rounded-full bg-black/65 px-2 py-0.5 text-[10px] font-medium text-white backdrop-blur-sm">
                                              <Layers className="h-2.5 w-2.5" />
                                              +{photo.redundantFoldedCount}
                                            </span>
                                          )}
                                        </>
                                      )}
                                    </div>
                                    {isTop && (
                                      <div className="mt-1.5 truncate px-1 text-[11px] font-medium text-[#1C1917]">
                                        {photo.title}
                                      </div>
                                    )}
                                  </motion.div>
                                );
                              })}
                          </div>
                        )}
                      </motion.div>
                    );
                  })}
                </div>
              )}
            </LayoutGroup>
          )}

          {/* Doubt Inquiry Card (Unified Panel style) */}
          {project.doubt && viewMode === 'magnet' && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-[18px] bg-white px-5 py-3.5 text-xs shadow-[0_1px_2px_rgba(0,0,0,0.04),0_8px_24px_rgba(0,0,0,0.04)]">
              <div>
                <span className="font-semibold text-[#1C1917]">待确认联系 · </span>
                <span className="text-[#78716C]">{project.doubt.question}</span>
              </div>
              {project.doubt.status === 'pending' ? (
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => onAnswerDoubt('confirmed_same')}
                    className="apple-press inline-flex items-center gap-1 rounded-full bg-[#1C1917] px-3 py-1 text-[11px] font-medium text-[#FAF8F5]"
                  >
                    <Check className="h-3 w-3" />
                    是同一件
                  </button>
                  <button
                    onClick={() => onAnswerDoubt('confirmed_different')}
                    className="apple-press inline-flex items-center gap-1 rounded-full bg-black/[0.05] px-3 py-1 text-[11px] font-medium text-[#78716C] hover:text-[#1C1917]"
                  >
                    <X className="h-3 w-3" />
                    不是
                  </button>
                </div>
              ) : (
                <span className="text-[11px] font-medium text-[#78716C]">
                  {project.doubt.status === 'confirmed_same' ? '已确认同一作品' : '已解除关联'}
                </span>
              )}
            </div>
          )}
        </div>

        {/* Right (4 cols): Unified Apple Surface Panel + Hairlines */}
        <aside className="space-y-5 lg:col-span-4">
          <div className="divide-y divide-black/[0.07] overflow-hidden rounded-[22px] bg-white shadow-[0_1px_3px_rgba(0,0,0,0.05),0_14px_40px_rgba(0,0,0,0.05)]">
            <div className="flex items-center justify-between px-5 py-4">
              <div className="flex items-center gap-2.5">
                <span className="flex items-center -space-x-1.5">
                  {Object.values(TEAM_MEMBERS).map((m) => (
                    <span
                      key={m.id}
                      style={{ backgroundColor: m.avatarColor }}
                      className="flex h-6 w-6 items-center justify-center rounded-full text-[10px] font-medium text-white ring-2 ring-white"
                    >
                      {m.name[0]}
                    </span>
                  ))}
                </span>
                <span className="text-[14px] font-semibold tracking-tight text-[#1C1917]">
                  共拍建议
                </span>
              </div>
              <AppleAddPhotoCascade
                iconOnly
                label={isUploading ? '解析中...' : '添加照片'}
                direction="down"
                align="right"
                onOpenAlbumWheel={() => setViewMode('album')}
                onUploadLocalFile={() => fileRef.current?.click()}
                onSimulateCapture={onSimulateCapture}
              />
            </div>

            <div className="px-5 py-4">
              <p className="text-[13.5px] leading-relaxed text-[#424245]">
                小夏大半时间在帮大家拍照，可以让语乐或阿泽帮小夏补拍一张正在做手工的侧影。
              </p>
            </div>

            <div className="flex items-center justify-between px-5 py-3 text-[12px] text-[#78716C]">
              <span>已汇聚 {totalPhotos} 个瞬间</span>
              <span className="tabular-nums font-medium text-[#1C1917]">
                小夏出镜 {Math.max(12, xiaoxiaRate)}%
              </span>
            </div>

            <button
              onClick={() => setViewMode('album')}
              className="flex w-full items-center justify-between px-5 py-3.5 text-left text-[13px] font-medium text-[#1C1917] transition-colors hover:bg-black/[0.02]"
            >
              <span className="inline-flex items-center gap-2">
                <Disc3 className="h-4 w-4 text-[#C86D51]" />
                打开 3D 专辑轮盘挑图
              </span>
              <ArrowRight className="h-3.5 w-3.5 text-[#78716C]" />
            </button>
          </div>

          <input
            ref={fileRef}
            type="file"
            multiple
            accept="image/*"
            className="hidden"
            onChange={async (e) => {
              const files = Array.from(e.target.files ?? []).slice(0, Math.max(0, 20 - project.photos.length));
              e.target.value = '';
              if (!files.length) return;
              setIsUploading(true);
              try { for (const file of files) await onUploadRealPhoto(file); }
              catch (error) { window.alert(error instanceof Error ? error.message : '照片读取失败'); }
              finally { setIsUploading(false); }
            }}
          />

          <AnimatePresence>
            {lastPixelReport && (
              <motion.div
                initial={{ opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                className="rounded-[18px] bg-white p-4 font-mono text-[11px] leading-relaxed text-[#78716C] shadow-[0_1px_2px_rgba(0,0,0,0.04)]"
              >
                {lastPixelReport}
              </motion.div>
            )}
          </AnimatePresence>
        </aside>
      </div>

      {/* Apple Photos Quick-Look Modal */}
      <AnimatePresence>
        {quickLookPhoto && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.2 }}
            onClick={() => setQuickLookPhoto(null)}
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/35 p-4 backdrop-blur-md"
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.94, y: 12 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.96, y: 8 }}
              transition={{ type: 'spring', bounce: 0.08, duration: 0.34 }}
              onClick={(e) => e.stopPropagation()}
              className="w-full max-w-md overflow-hidden rounded-[22px] bg-white p-3 shadow-[0_2px_8px_rgba(0,0,0,0.10),0_30px_80px_rgba(0,0,0,0.24)]"
            >
              <div className="relative aspect-[4/3] w-full overflow-hidden rounded-[16px] bg-stone-100">
                <img
                  src={quickLookPhoto.url}
                  alt={quickLookPhoto.title}
                  className="h-full w-full object-cover"
                />
                <button
                  onClick={() => setQuickLookPhoto(null)}
                  className="apple-glass-pill apple-press absolute right-2.5 top-2.5 flex h-7 w-7 items-center justify-center rounded-full text-[#1C1917]"
                  aria-label="关闭"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
              <div className="px-2 pb-2 pt-3">
                <div className="flex items-center justify-between">
                  <h4 className="text-[15px] font-semibold text-[#1C1917]">
                    {quickLookPhoto.title}
                  </h4>
                  <span className="text-[11px] text-[#78716C]">
                    {TEAM_MEMBERS[quickLookPhoto.uploaderId].name} · {quickLookPhoto.groupName}
                  </span>
                </div>
                {quickLookPhoto.memberNote && (
                  <p className="mt-1 text-[12.5px] text-[#78716C]">{quickLookPhoto.memberNote}</p>
                )}
                <div className="mt-4 flex items-center gap-2">
                  <button
                    onClick={() => {
                      onSelectForJournal(quickLookPhoto.id);
                    }}
                    className={`apple-press flex flex-1 items-center justify-center gap-1.5 rounded-full py-2 text-xs font-medium ${
                      storyline.selectedPhotoIds.includes(quickLookPhoto.id)
                        ? 'bg-[#C86D51] text-white'
                        : 'bg-[#1C1917] text-[#FAF8F5]'
                    }`}
                  >
                    <Check className="h-3.5 w-3.5" />
                    {storyline.selectedPhotoIds.includes(quickLookPhoto.id) ? '已选入手账' : '选入手账'}
                  </button>
                  <button
                    onClick={() => {
                      onSetHeroPhoto(quickLookPhoto.id);
                      setQuickLookPhoto(null);
                    }}
                    className="apple-press inline-flex items-center gap-1 rounded-full bg-black/[0.06] px-3.5 py-2 text-xs font-medium text-[#1C1917] hover:bg-black/[0.10]"
                  >
                    <Star className="h-3.5 w-3.5" />
                    设为主图
                  </button>
                  <button
                    onClick={() => {
                      const target = quickLookPhoto;
                      setQuickLookPhoto(null);
                      onOpenBrushCutout(target);
                    }}
                    className="apple-press inline-flex h-8 w-8 items-center justify-center rounded-full bg-black/[0.06] text-[#1C1917] hover:bg-black/[0.10]"
                    aria-label="画笔抠图"
                  >
                    <Scissors className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};
