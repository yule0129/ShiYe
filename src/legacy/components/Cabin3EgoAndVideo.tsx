import React, { useEffect, useMemo, useState } from 'react';
import { motion, AnimatePresence, LayoutGroup } from 'framer-motion';
import {
  Play,
  Pause,
  RotateCcw,
  Download,
  Shield,
  FileJson,
  CheckCircle2,
  ArrowLeftRight,
} from 'lucide-react';
import { MemberId, PhotoItem, RecordProject, StorylineOption } from '../types/shiye';
import { TEAM_MEMBERS } from '../data/mock_activity';

interface Cabin3EgoAndVideoProps {
  project: RecordProject;
  storyline: StorylineOption;
  onApplyToJournal?: (title: string, subtitle: string, heroPhotoId: string) => void;
  onPublishVersion: () => void;
}

const EGO_VOICES: Record<
  'all' | MemberId,
  { title: string; subtitle: string; focusPhotoId: string; blindSpotNote?: string }
> = {
  all: {
    title: '周末校园手作市集 · 全员群像版',
    subtitle: '三个人站在不同角度拍下的画面，拼在一起刚好是完整的周六下午。',
    focusPhotoId: 'm1',
  },
  user_a: {
    title: '小夏的主角视角 · 平时总在掌镜',
    subtitle: '虽然大半时间都在帮大家拍照，但阿泽和语乐替我留住了合照和热闹的市集。',
    focusPhotoId: 'm6',
    blindSpotNote: '此高光合照由阿泽从正面抓拍补齐小夏的盲区',
  },
  user_b: {
    title: '语乐的主角视角 · 第一次做手工',
    subtitle: '挑颜色挑了半天，涂完第一层奶蓝色釉色的时候超紧张，好在成品很好看。',
    focusPhotoId: 'm4',
    blindSpotNote: '包含语乐的桌面调色与半成品细节视角',
  },
  user_c: {
    title: '阿泽的主角视角 · 送给室友的礼物',
    subtitle: '记录下做好的小挂件特写，还有大家手上沾着颜料一起笑的瞬间。',
    focusPhotoId: 'm5',
    blindSpotNote: '阿泽拍摄的成品微距与收尾合影',
  },
};

const KEN_BURNS_PRESETS = [
  { fromX: -14, toX: 12, fromY: 8, toY: -6, rot: -1.5 },
  { fromX: 14, toX: -10, fromY: -8, toY: 8, rot: 1.4 },
  { fromX: -10, toX: 14, fromY: -6, toY: 10, rot: -1.1 },
  { fromX: 12, toX: -12, fromY: 10, toY: -8, rot: 1.2 },
];

const IOSSwitch: React.FC<{ checked: boolean; onChange: (v: boolean) => void }> = ({
  checked,
  onChange,
}) => (
  <button
    type="button"
    role="switch"
    aria-checked={checked}
    onClick={() => onChange(!checked)}
    className={`relative inline-flex h-[28px] w-[46px] shrink-0 cursor-pointer items-center rounded-full p-[2px] transition-colors duration-200 ${
      checked ? 'bg-[#C86D51]' : 'bg-black/[0.14]'
    }`}
  >
    <motion.span
      layout
      transition={{ type: 'spring', stiffness: 520, damping: 32 }}
      className={`block h-[24px] w-[24px] rounded-full bg-white shadow-[0_2px_6px_rgba(0,0,0,0.22)] ${
        checked ? 'translate-x-[18px]' : 'translate-x-0'
      }`}
    />
  </button>
);

export const Cabin3EgoAndVideo: React.FC<Cabin3EgoAndVideoProps> = ({
  project,
  storyline,
  onApplyToJournal,
  onPublishVersion,
}) => {
  const [perspective, setPerspective] = useState<'all' | MemberId>('all');
  const [promotedId, setPromotedId] = useState<string | null>(null);
  const [deckMode, setDeckMode] = useState<'stack' | 'grid'>('stack');
  const [videoIdx, setVideoIdx] = useState(0);
  const [isPlaying, setIsPlaying] = useState(true);
  const [hideNotes, setHideNotes] = useState(false);
  const [onlyPublic, setOnlyPublic] = useState(true);
  const [publishedMsg, setPublishedMsg] = useState<string | null>(null);

  const egoInfo = EGO_VOICES[perspective];

  const orderedPhotos = useMemo(() => {
    const base = storyline.selectedPhotoIds
      .map((id) => project.photos.find((p) => p.id === id))
      .filter((p): p is PhotoItem => Boolean(p));
    const targetId = promotedId || egoInfo.focusPhotoId;
    const focus = project.photos.find((p) => p.id === targetId);
    if (!focus) return base;
    return [focus, ...base.filter((p) => p.id !== focus.id)];
  }, [project.photos, storyline.selectedPhotoIds, egoInfo.focusPhotoId, promotedId]);

  const heroPhoto = orderedPhotos[0];
  const supportPhotos = orderedPhotos.slice(1, 5);
  const spreadPhotos = useMemo(() => orderedPhotos.slice(0, 4), [orderedPhotos]);

  useEffect(() => {
    if (!isPlaying || spreadPhotos.length === 0) return;
    const t = setInterval(() => {
      setVideoIdx((i) => (i + 1) % spreadPhotos.length);
    }, 3200);
    return () => clearInterval(t);
  }, [isPlaying, spreadPhotos.length]);

  const exportable = orderedPhotos.filter((p) => !onlyPublic || p.shareScope !== 'team_only');

  const handleExportPng = () => {
    const canvas = document.createElement('canvas');
    canvas.width = 760;
    canvas.height = 960;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.fillStyle = '#FFFFFF';
    ctx.fillRect(0, 0, 760, 960);
    ctx.fillStyle = '#18181B';
    ctx.font = 'bold 26px sans-serif';
    ctx.fillText(egoInfo.title, 48, 72);
    ctx.fillStyle = '#52525B';
    ctx.font = '14px sans-serif';
    ctx.fillText(egoInfo.subtitle, 48, 106);

    exportable.slice(0, 4).forEach((p, idx) => {
      const y = 148 + idx * 190;
      ctx.fillStyle = '#F7F7F5';
      ctx.beginPath();
      ctx.roundRect(48, y, 664, 165, 12);
      ctx.fill();
      ctx.fillStyle = '#18181B';
      ctx.font = 'bold 16px sans-serif';
      ctx.fillText(p.title, 72, y + 42);
      ctx.fillStyle = '#52525B';
      ctx.font = '13px sans-serif';
      ctx.fillText(storyline.photoCaptions[p.id] || '', 72, y + 76);
      if (!hideNotes && p.memberNote) {
        ctx.fillStyle = '#A1A1AA';
        ctx.fillText(`备注：${p.memberNote}`, 72, y + 110);
      }
    });
    const a = document.createElement('a');
    a.href = canvas.toDataURL('image/png');
    a.download = `${project.title}-${perspective}.png`;
    a.click();
  };

  const handleExportDraft = () => {
    const draft = {
      format: 'Jianying_CapCut_Draft_Compatible',
      perspective,
      title: egoInfo.title,
      tracks: orderedPhotos.map((p, idx) => ({
        clipIndex: idx,
        media: p.url,
        durationSec: 3.2,
        cameraPan: idx % 2 === 0 ? 'zoom_in' : 'pan_right',
        subtitle: storyline.photoCaptions[p.id] || p.title,
      })),
    };
    const blob = new Blob([JSON.stringify(draft, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${project.title}-jianying-draft.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const activeStationIdx = videoIdx % Math.max(1, spreadPhotos.length);
  const currentVideoPhoto = spreadPhotos[activeStationIdx];
  const kb = KEN_BURNS_PRESETS[activeStationIdx % KEN_BURNS_PRESETS.length];

  return (
    <div className="mx-auto max-w-[1200px] space-y-8 px-6 py-8">
      {/* Top: Apple Photos Perspective Hero Showcase + Shared-Element Support Stack */}
      <section className="rounded-[22px] bg-white p-6 shadow-[0_1px_3px_rgba(0,0,0,0.05),0_14px_40px_rgba(0,0,0,0.05)]">
        <div className="flex flex-col gap-4 border-b border-black/[0.06] pb-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0">
            <h2 className="font-serif text-xl font-semibold tracking-tight text-[#1C1917]">
              {egoInfo.title}
            </h2>
            <p className="mt-1 text-[13px] text-[#78716C]">{egoInfo.subtitle}</p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="apple-segmented-track inline-flex shrink-0 rounded-full p-1 text-xs font-medium">
              {(
                [
                  { id: 'all', label: '全员' },
                  { id: 'user_a', label: '小夏' },
                  { id: 'user_b', label: '语乐' },
                  { id: 'user_c', label: '阿泽' },
                ] as const
              ).map((tab) => {
                const active = perspective === tab.id;
                const m = tab.id !== 'all' ? TEAM_MEMBERS[tab.id] : null;
                return (
                  <button
                    key={tab.id}
                    onClick={() => {
                      if (perspective === tab.id) return;
                      setPerspective(tab.id);
                      setPromotedId(null);
                      setVideoIdx(0);
                    }}
                    className={`apple-press relative inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-3.5 py-1.5 ${
                      active ? 'text-[#1C1917]' : 'text-[#78716C] hover:text-[#1C1917]'
                    }`}
                  >
                    {active && (
                      <motion.span
                        layoutId="ego-perspective-pill"
                        transition={{ type: 'spring', bounce: 0.14, duration: 0.35 }}
                        className="apple-segmented-thumb absolute inset-0 rounded-full"
                      />
                    )}
                    <span className="relative z-10 inline-flex items-center gap-1.5">
                      {m && (
                        <span
                          className="h-2 w-2 rounded-full"
                          style={{ backgroundColor: m.avatarColor }}
                        />
                      )}
                      {tab.label}
                    </span>
                  </button>
                );
              })}
            </div>

            {onApplyToJournal && heroPhoto && (
              <button
                onClick={() =>
                  onApplyToJournal(egoInfo.title, egoInfo.subtitle, heroPhoto.id)
                }
                className="apple-press rounded-full bg-[#1C1917] px-3.5 py-1.5 text-xs font-medium text-[#FAF8F5] shadow-xs hover:bg-[#292524]"
              >
                同步到手账
              </button>
            )}
          </div>
        </div>

        {/* Shared-Element matchedGeometryEffect Showcase (7-col Lead Hero + 5-col Support Deck) */}
        <LayoutGroup id="cabin3-ego-group">
          <div className="mt-6 grid grid-cols-1 items-center gap-6 lg:grid-cols-12">
            {/* Lead Hero Frame (7 cols) */}
            {heroPhoto && (
              <div className="lg:col-span-7">
                <motion.div
                  layoutId={`ego-shared-${heroPhoto.id}`}
                  transition={{ type: 'spring', bounce: 0.08, duration: 0.52 }}
                  className="relative aspect-[16/10] w-full overflow-hidden rounded-[20px] bg-stone-100 shadow-[0_12px_32px_rgba(28,25,23,0.12)] ring-1 ring-black/[0.06]"
                >
                  <img
                    src={heroPhoto.url}
                    alt={heroPhoto.title}
                    className="h-full w-full object-cover"
                  />
                  {/* Minimal Top-Left Uploader Glass Pill */}
                  <span className="apple-glass-pill absolute left-3.5 top-3.5 inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-medium text-[#1C1917]">
                    <span
                      className="h-2 w-2 rounded-full"
                      style={{ backgroundColor: TEAM_MEMBERS[heroPhoto.uploaderId].avatarColor }}
                    />
                    {TEAM_MEMBERS[heroPhoto.uploaderId].name} · {heroPhoto.groupName}
                  </span>

                  {/* Bottom Subtle Gradient Caption */}
                  <div className="pointer-events-none absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/70 via-black/20 to-transparent px-5 pb-4 pt-10">
                    <p className="font-serif text-sm font-medium text-white">
                      {storyline.photoCaptions[heroPhoto.id] || heroPhoto.title}
                    </p>
                    {egoInfo.blindSpotNote && (
                      <p className="mt-0.5 text-[11px] text-white/75">{egoInfo.blindSpotNote}</p>
                    )}
                  </div>
                </motion.div>
              </div>
            )}

            {/* Supporting Cards (5 cols): Interactive Apple Stack <-> 2x2 Contact Grid */}
            <div className="flex flex-col justify-between lg:col-span-5">
              <div className="mb-3 flex items-center justify-between">
                <span className="text-xs font-medium text-[#78716C]">
                  点击任意视角切换为主图
                </span>
                <button
                  onClick={() => setDeckMode((m) => (m === 'stack' ? 'grid' : 'stack'))}
                  aria-label="切换排列"
                  className="apple-press inline-flex h-7 w-7 items-center justify-center rounded-full bg-black/[0.05] text-[#1C1917] hover:bg-black/[0.09]"
                >
                  <ArrowLeftRight className="h-3.5 w-3.5" />
                </button>
              </div>

              {deckMode === 'stack' ? (
                /* Tactile Overlapping Apple Wallet / Photo Stack */
                <div className="relative flex h-[280px] items-center justify-center">
                  {supportPhotos.map((sp, sIdx) => {
                    const member = TEAM_MEMBERS[sp.uploaderId];
                    const offsetY = (sIdx - 1.5) * 34;
                    const offsetX = (sIdx % 2 === 0 ? -1 : 1) * 8;
                    const rot = (sIdx - 1.5) * 3.2;
                    return (
                      <motion.button
                        key={sp.id}
                        type="button"
                        layoutId={`ego-shared-${sp.id}`}
                        onClick={() => setPromotedId(sp.id)}
                        whileHover={{ x: offsetX - 18, scale: 1.03, zIndex: 40 }}
                        whileTap={{ scale: 0.98 }}
                        transition={{ type: 'spring', bounce: 0.1, duration: 0.48 }}
                        style={{
                          zIndex: 20 - sIdx,
                          x: offsetX,
                          y: offsetY,
                          rotate: rot,
                        }}
                        className="group absolute w-full max-w-[300px] overflow-hidden rounded-[16px] bg-white p-1.5 text-left shadow-[0_10px_28px_rgba(28,25,23,0.12)] ring-1 ring-black/[0.07]"
                      >
                        <div className="relative aspect-[16/9] w-full overflow-hidden rounded-[12px] bg-stone-100">
                          <img
                            src={sp.url}
                            alt={sp.title}
                            className="h-full w-full object-cover"
                          />
                          <span className="apple-glass-pill absolute left-2 top-2 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium text-[#1C1917]">
                            <span
                              className="h-1.5 w-1.5 rounded-full"
                              style={{ backgroundColor: member.avatarColor }}
                            />
                            {member.name}
                          </span>
                          <span className="apple-glass-pill absolute bottom-2 right-2 flex h-6 w-6 items-center justify-center rounded-full text-[#1C1917] opacity-0 transition-opacity group-hover:opacity-100">
                            <ArrowLeftRight className="h-3 w-3" />
                          </span>
                        </div>
                      </motion.button>
                    );
                  })}
                </div>
              ) : (
                /* 2x2 Contact Grid */
                <div className="grid grid-cols-2 gap-3">
                  {supportPhotos.map((sp) => {
                    const member = TEAM_MEMBERS[sp.uploaderId];
                    return (
                      <motion.button
                        key={sp.id}
                        type="button"
                        layoutId={`ego-shared-${sp.id}`}
                        onClick={() => setPromotedId(sp.id)}
                        whileHover={{ y: -2, scale: 1.02 }}
                        whileTap={{ scale: 0.97 }}
                        transition={{ type: 'spring', bounce: 0.1, duration: 0.45 }}
                        className="group overflow-hidden rounded-[14px] bg-[#FBF9F5] p-1.5 text-left shadow-[0_2px_8px_rgba(0,0,0,0.06)] ring-1 ring-black/[0.06]"
                      >
                        <div className="relative aspect-[4/3] w-full overflow-hidden rounded-[10px] bg-stone-100">
                          <img
                            src={sp.url}
                            alt={sp.title}
                            className="h-full w-full object-cover"
                          />
                          <span
                            className="absolute left-1.5 top-1.5 h-2 w-2 rounded-full ring-1 ring-white"
                            style={{ backgroundColor: member.avatarColor }}
                          />
                        </div>
                        <div className="mt-1 truncate px-0.5 text-[11px] font-medium text-[#1C1917]">
                          {sp.title}
                        </div>
                      </motion.button>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </LayoutGroup>
      </section>

      {/* Bottom Split: Apple Photos "Memory Movie" Cinema Player + Inset-Grouped Export */}
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
        {/* Left (7 cols): True Full-Bleed Apple Photos Memory Movie Player */}
        <section className="rounded-[22px] bg-[#1C1917] p-5 text-white shadow-[0_1px_3px_rgba(0,0,0,0.08),0_14px_40px_rgba(0,0,0,0.12)] lg:col-span-7">
          <div className="mb-3 flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs text-stone-300">
              <span className="font-medium text-white">回忆短片</span>
              <span className="tabular-nums font-mono text-stone-400">
                {activeStationIdx + 1} / {Math.max(1, spreadPhotos.length)}
              </span>
            </div>
          </div>

          {currentVideoPhoto && (
            <div className="relative aspect-[16/9] w-full overflow-hidden rounded-[16px] bg-stone-900">
              {/* Top Segmented Apple Photos Memory Progress Bars */}
              <div className="absolute inset-x-3.5 top-3 z-30 grid grid-cols-4 gap-1.5">
                {spreadPhotos.map((sp, segIdx) => {
                  const isPast = segIdx < activeStationIdx;
                  const isCurrent = segIdx === activeStationIdx;
                  return (
                    <button
                      key={sp.id}
                      onClick={() => {
                        setVideoIdx(segIdx);
                        setIsPlaying(false);
                      }}
                      aria-label={`跳至第 ${segIdx + 1} 幕`}
                      className="h-1 overflow-hidden rounded-full bg-white/25"
                    >
                      {isPast ? (
                        <div className="h-full w-full bg-white" />
                      ) : isCurrent ? (
                        <motion.div
                          key={`${sp.id}-${isPlaying}`}
                          initial={{ width: '0%' }}
                          animate={{ width: isPlaying ? '100%' : '50%' }}
                          transition={{
                            duration: isPlaying ? 3.2 : 0.3,
                            ease: 'linear',
                          }}
                          className="h-full bg-white"
                        />
                      ) : null}
                    </button>
                  );
                })}
              </div>

              {/* 3-Plane Ken Burns Documentary Composition */}
              <AnimatePresence mode="popLayout">
                <motion.div
                  key={currentVideoPhoto.id}
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                  transition={{ duration: 0.55, ease: [0.23, 1, 0.32, 1] }}
                  className="absolute inset-0 flex items-center justify-center"
                >
                  {/* Plane 1: Ambient Color-Matched Blurred Backdrop */}
                  <motion.img
                    src={currentVideoPhoto.url}
                    alt=""
                    aria-hidden
                    initial={{ scale: 1.15 }}
                    animate={{ scale: 1.24 }}
                    transition={{ duration: 3.2, ease: 'easeOut' }}
                    className="pointer-events-none absolute inset-0 h-full w-full object-cover opacity-55 blur-2xl saturate-150"
                  />
                  <div className="pointer-events-none absolute inset-0 bg-black/25" />

                  {/* Plane 2: Midground Gliding Polaroid Subject */}
                  <motion.div
                    initial={{ scale: 0.96, x: kb.fromX, y: kb.fromY, rotate: kb.rot }}
                    animate={{ scale: 1.04, x: kb.toX, y: kb.toY, rotate: kb.rot * 0.4 }}
                    transition={{ duration: 3.2, ease: [0.25, 0.1, 0.25, 1] }}
                    className="relative z-10 w-[68%] max-w-[380px] overflow-hidden rounded-[14px] bg-white p-2 pb-2.5 shadow-[0_24px_60px_rgba(0,0,0,0.45)]"
                  >
                    <div className="relative aspect-[16/10] w-full overflow-hidden rounded-[10px] bg-stone-100">
                      <img
                        src={currentVideoPhoto.url}
                        alt={currentVideoPhoto.title}
                        className="h-full w-full object-cover"
                      />
                      <span className="apple-glass-pill absolute left-2 top-2 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium text-[#1C1917]">
                        <span
                          className="h-1.5 w-1.5 rounded-full"
                          style={{
                            backgroundColor:
                              TEAM_MEMBERS[currentVideoPhoto.uploaderId].avatarColor,
                          }}
                        />
                        {TEAM_MEMBERS[currentVideoPhoto.uploaderId].name}
                      </span>
                    </div>
                  </motion.div>

                  {/* Plane 3: Foreground 1.2x Parallax Handwritten Caption (+120ms Lead/Follower delay) */}
                  <motion.div
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.4, delay: 0.12, ease: [0.23, 1, 0.32, 1] }}
                    className="pointer-events-none absolute inset-x-0 bottom-16 z-20 px-6 text-center"
                  >
                    <p className="font-serif text-sm text-white drop-shadow-[0_2px_8px_rgba(0,0,0,0.65)]">
                      “{storyline.photoCaptions[currentVideoPhoto.id] || currentVideoPhoto.title}”
                    </p>
                  </motion.div>
                </motion.div>
              </AnimatePresence>

              {/* Bottom Liquid Glass Media Scrubber Capsule */}
              <div className="absolute inset-x-3 bottom-3 z-30 flex items-center justify-between gap-2 rounded-2xl bg-black/55 px-3 py-2 backdrop-blur-xl ring-1 ring-white/15">
                <div className="flex items-center gap-1.5">
                  <button
                    onClick={() => setIsPlaying((v) => !v)}
                    className="apple-press flex h-7 w-7 items-center justify-center rounded-full bg-white/15 text-white hover:bg-white/25"
                    aria-label={isPlaying ? '暂停' : '播放'}
                  >
                    {isPlaying ? (
                      <Pause className="h-3.5 w-3.5" />
                    ) : (
                      <Play className="h-3.5 w-3.5" />
                    )}
                  </button>
                  <button
                    onClick={() => setVideoIdx(0)}
                    className="apple-press flex h-7 w-7 items-center justify-center rounded-full bg-white/10 text-white/80 hover:bg-white/20 hover:text-white"
                    aria-label="重播"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                  </button>
                </div>

                <div className="flex flex-1 items-center justify-center gap-1.5 overflow-x-auto px-1">
                  {spreadPhotos.map((sp, cIdx) => {
                    const isActiveChapter = cIdx === activeStationIdx;
                    return (
                      <button
                        key={sp.id}
                        onClick={() => {
                          setVideoIdx(cIdx);
                          setIsPlaying(false);
                        }}
                        className={`apple-press flex shrink-0 items-center gap-1.5 rounded-full p-1 pr-2.5 text-[10px] font-medium transition-colors ${
                          isActiveChapter
                            ? 'bg-white text-[#1C1917] shadow-xs'
                            : 'bg-white/10 text-white/80 hover:bg-white/20'
                        }`}
                      >
                        <img
                          src={sp.url}
                          alt={sp.title}
                          className="h-5 w-5 rounded-full object-cover"
                        />
                        <span className="max-w-[72px] truncate">{sp.title}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
          )}
        </section>

        {/* Right (5 cols): iOS Inset-Grouped Settings Panel with Real UISwitch Toggles */}
        <section className="flex flex-col justify-between rounded-[22px] bg-white p-6 shadow-[0_1px_3px_rgba(0,0,0,0.05),0_14px_40px_rgba(0,0,0,0.05)] lg:col-span-5">
          <div className="space-y-4">
            <div>
              <h3 className="text-[16px] font-semibold tracking-tight text-[#1C1917]">
                协作确认与隐私脱敏导出
              </h3>
              <p className="mt-1 text-xs text-[#78716C]">
                当前版本：{project.versionLabel} · 已保护队友锁定项
              </p>
            </div>

            <div className="divide-y divide-black/[0.06] overflow-hidden rounded-[16px] bg-[#F4F1EA]/70 text-xs">
              <div className="flex items-center justify-between px-4 py-3.5">
                <div className="flex items-center gap-2.5">
                  <Shield className="h-4 w-4 text-[#78716C]" />
                  <span className="font-medium text-[#1C1917]">导出时隐藏私人原话备注</span>
                </div>
                <IOSSwitch checked={hideNotes} onChange={setHideNotes} />
              </div>
              <div className="flex items-center justify-between px-4 py-3.5">
                <span className="font-medium text-[#1C1917]">
                  仅导出允许公开的照片 ({exportable.length} 张)
                </span>
                <IOSSwitch checked={onlyPublic} onChange={setOnlyPublic} />
              </div>
            </div>

            {publishedMsg && (
              <div className="flex items-center gap-1.5 rounded-xl bg-[#F4F1EA] px-3.5 py-2.5 text-xs font-medium text-[#1C1917]">
                <CheckCircle2 className="h-4 w-4 text-[#5F7A6E]" />
                {publishedMsg}
              </div>
            )}
          </div>

          <div className="mt-5 space-y-2.5">
            <button
              onClick={() => {
                onPublishVersion();
                setPublishedMsg('已确认发布成品版本');
              }}
              className="apple-press w-full rounded-full border border-black/[0.10] bg-white py-2.5 text-xs font-medium text-[#1C1917] hover:bg-black/[0.03]"
            >
              提交协作确认并发布成品
            </button>
            <div className="grid grid-cols-2 gap-2.5">
              <button
                onClick={handleExportPng}
                className="apple-press inline-flex items-center justify-center gap-1.5 rounded-full bg-[#1C1917] py-2.5 text-xs font-medium text-[#FAF8F5] hover:bg-[#292524]"
              >
                <Download className="h-3.5 w-3.5" />
                导出 PLOG 长图
              </button>
              <button
                onClick={handleExportDraft}
                className="apple-press inline-flex items-center justify-center gap-1.5 rounded-full bg-black/[0.05] py-2.5 text-xs font-medium text-[#1C1917] hover:bg-black/[0.09]"
              >
                <FileJson className="h-3.5 w-3.5" />
                剪映草稿工程
              </button>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
};
