import { readExifCaptureTime } from '../../shared/plogLayout.mjs';
import { readMergedWorkspace, saveMergedWorkspace } from '../merged/workspaceStorage';
import React, { useEffect, useRef, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  FolderOpen,
  Scissors,
  PenTool,
  Sparkles,
  Send,
  Undo2,
  Redo2,
  Trash2,
  X,
  ArrowLeftRight,
  Plus,
  Images,
  Upload,
  Camera,
} from 'lucide-react';
import {
  FreehandStroke,
  PhotoItem,
  PhotoRole,
  RecordProject,
} from './types/shiye';
import { INITIAL_PROJECTS, TEAM_MEMBERS } from './data/mock_activity';
import { Cabin1Workbench } from './components/Cabin1Workbench';
import { ModelJournalCanvas as PlogPageCanvas, JournalExportOptions } from '../merged/ModelJournalCanvas';
import { Cabin3EgoAndVideo } from './components/Cabin3EgoAndVideo';
import { Cabin4MemoryAndLab } from './components/Cabin4MemoryAndLab';
import { StoryAndEvidenceSidebar } from './components/StoryAndEvidenceSidebar';
import { BrushCutoutModal } from './components/BrushCutoutModal';
import { PrivacyExportModal } from './components/PrivacyExportModal';
import { AppleAlbumCarouselModal } from './components/AppleAlbumCarouselModal';
import {
  MorphingPopover,
  DynamicIslandPill,
  ExpandableGlassDock,
} from './components/AppleMorphingPrimitives';

type WorkspaceCabin = 'cabin1' | 'cabin2' | 'cabin3' | 'cabin4';

const CABIN_TABS: Array<{ id: WorkspaceCabin; label: string }> = [
  { id: 'cabin1', label: '现场' },
  { id: 'cabin2', label: '手账' },
  { id: 'cabin3', label: '视角' },
  { id: 'cabin4', label: '书架' },
];

const NL_QUICK_PROMPTS = [
  '更想突出大家一起做东西。',
  '这张合照一定要留。',
  '这一页太满，留白多一点。',
  '保留贴纸，只改这句话。',
  '这两张不是同一个作品。',
];

export function App() {
  const journalExportRef = useRef<((options: JournalExportOptions) => Promise<string>) | null>(null);
  const [activeCabin, setActiveCabin] = useState<WorkspaceCabin>('cabin2');
  const [projects, setProjects] = useState<RecordProject[]>(INITIAL_PROJECTS);
  const [activeProjectId, setActiveProjectId] = useState<string>('proj_market');
  const [spaciousMode, setSpaciousMode] = useState(false);

  // Cabin 2 Drawers & Modals
  const [isLibraryOpen, setIsLibraryOpen] = useState(false);
  const [isExportOpen, setIsExportOpen] = useState(false);
  const [isAlbumWheelOpen, setIsAlbumWheelOpen] = useState(false);
  const [cutoutPhoto, setCutoutPhoto] = useState<PhotoItem | null>(null);
  const [islandExpanded, setIslandExpanded] = useState(false);
  const quickUploadRef = useRef<HTMLInputElement>(null);

  // Bottom Dock unified expandable panel (Cabin 2)
  const [activeDockPanel, setActiveDockPanel] = useState<'add' | 'ai' | 'doodle' | null>(null);
  const [storyPopoverOpen, setStoryPopoverOpen] = useState(false);
  const [nlInput, setNlInput] = useState('');
  const [customDoodlePrompt, setCustomDoodlePrompt] = useState('');
  const [inferenceStatus, setInferenceStatus] = useState<string | null>(null);
  const [lastPixelReport, setLastPixelReport] = useState<string | null>(null);
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const [tacitScore, setTacitScore] = useState(84);
  const [hasAddedBtsSticker, setHasAddedBtsSticker] = useState(false);
  const [hasGrownCandidNode, setHasGrownCandidNode] = useState(false);
  const [gachaSeed, setGachaSeed] = useState(0);

  // Freehand Pen
  const [penActive, setPenActive] = useState(false);
  const [penColor, setPenColor] = useState('#18181B');
  const [workspaceReady, setWorkspaceReady] = useState(false);
  const [strokePages, setStrokePages] = useState<Record<string, FreehandStroke[]>>({});
  const [redoPages, setRedoPages] = useState<Record<string, FreehandStroke[]>>({});
  useEffect(() => {
    let live = true;
    void readMergedWorkspace().then(saved => {
      if (!live) return;
      if (saved?.projects?.length) {
        setProjects(saved.projects);
        setActiveProjectId(saved.activeProjectId);
        setStrokePages(saved.strokePages ?? {});
      }
    }).catch(() => { if (live) setToastMsg('本地记录读取失败，当前可继续编辑'); })
      .finally(() => { if (live) setWorkspaceReady(true); });
    return () => { live = false; };
  }, []);
  useEffect(() => {
    if (!workspaceReady) return;
    const timer = setTimeout(() => {
      void saveMergedWorkspace({ projects, activeProjectId, strokePages })
        .catch(() => setToastMsg('本地保存失败，请先导出成品备份'));
    }, 250);
    return () => clearTimeout(timer);
  }, [projects, activeProjectId, strokePages, workspaceReady]);

  const activeProject =
    projects.find((p) => p.id === activeProjectId) || projects[0];
  const activeStoryline =
    activeProject.storylines.find((s) => s.id === activeProject.activeStorylineId) ||
    activeProject.storylines[0];

  const strokeKey = `${activeProject.id}/${activeStoryline.id}`;
  const strokes = strokePages[strokeKey] ?? [];
  const redoStack = redoPages[strokeKey] ?? [];
  const setStrokes = (action: React.SetStateAction<FreehandStroke[]>) => {
    setStrokePages(previous => ({ ...previous, [strokeKey]: typeof action === 'function' ? action(previous[strokeKey] ?? []) : action }));
  };
  const setRedoStack = (action: React.SetStateAction<FreehandStroke[]>) => {
    setRedoPages(previous => ({ ...previous, [strokeKey]: typeof action === 'function' ? action(previous[strokeKey] ?? []) : action }));
  };

  const notify = (msg: string) => {
    setToastMsg(msg);
    setIslandExpanded(true);
    setTimeout(() => {
      setToastMsg(null);
      setIslandExpanded(false);
    }, 3000);
  };

  const bumpTacit = (reason: string) => {
    setTacitScore((prev) => {
      const next = Math.min(98, prev + 3);
      notify(`已捕捉你的${reason}偏好（默契度 ${prev}% → ${next}%），已同步微调未锁定区域`);
      return next;
    });
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setIsLibraryOpen(false);
        setIsExportOpen(false);
        setIsAlbumWheelOpen(false);
        setCutoutPhoto(null);
        setActiveDockPanel(null);
        setStoryPopoverOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const updateActiveProject = (updater: (p: RecordProject) => RecordProject) => {
    setProjects((prev) =>
      prev.map((p) => (p.id === activeProject.id ? updater(p) : p))
    );
  };

  const updateActiveStoryline = (
    updater: (s: typeof activeStoryline) => typeof activeStoryline
  ) => {
    updateActiveProject((p) => ({
      ...p,
      storylines: p.storylines.map((s) =>
        s.id === p.activeStorylineId ? updater(s) : s
      ),
    }));
  };

  const handleRunPyTorchInference = async () => {
    try {
      const pairs = activeProject.evidences.map((ev) => {
        const pA = activeProject.photos.find((p) => p.id === ev.fromPhotoId);
        const pB = activeProject.photos.find((p) => p.id === ev.toPhotoId);
        return {
          evidenceId: ev.id,
          photoA: {
            id: pA?.id,
            url: pA?.url,
            title: pA?.title,
            groupName: pA?.groupName,
            uploaderId: pA?.uploaderId,
            role: pA?.role,
            eventDate: pA?.eventDate,
          },
          photoB: {
            id: pB?.id,
            url: pB?.url,
            title: pB?.title,
            groupName: pB?.groupName,
            uploaderId: pB?.uploaderId,
            role: pB?.role,
            eventDate: pB?.eventDate,
          },
        };
      });

      const res = await fetch('/api/infer_relations', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pairs }),
      });
      if (!res.ok) throw new Error('Inference failed');
      const data = await res.json();

      updateActiveProject((p) => ({
        ...p,
        evidences: p.evidences.map((ev) => {
          const found = data.results?.find((r: { evidenceId: string }) => r.evidenceId === ev.id);
          if (!found) return ev;
          return {
            ...ev,
            modelAffinity: found.affinityScore,
            modelHeadClass: found.predictedRelation,
            attentionPeak: found.attentionPeak,
          };
        }),
      }));
      setInferenceStatus(`已完成 ${pairs.length} 组画面关联梳理`);
      notify('照片关联已重新梳理');
    } catch {
      setInferenceStatus('后端推理服务未连接，请确认 backend/server.py 运行在 8000 端口');
    }
  };

  const handleUploadRealPhoto = async (file: File) => {
    if (!file.type.startsWith('image/') || file.size > 18 * 1024 * 1024) throw Error('请选择每张小于 18 MB 的图片');
    const capturedAt = readExifCaptureTime(await file.arrayBuffer());
    const reader = new FileReader();
    const base64: string = await new Promise((resolve) => {
      reader.onload = () => resolve(String(reader.result || ''));
      reader.readAsDataURL(file);
    });

    let assignedGroup = '一起制作';
    let aspect: 'landscape' | 'portrait' | 'square' = 'landscape';
    let safeBlankPoint = { x: 0.78, y: 0.75 };
    let noteText = '刚上传的真实照片';

    const image = new Image();
    image.src = base64;
    await image.decode();
    const ratio = image.naturalWidth / image.naturalHeight;
    aspect = ratio > 1.15 ? 'landscape' : ratio < .85 ? 'portrait' : 'square';
    assignedGroup = '新上传素材';
    noteText = '已导入；V6.1 模型将在手账生成时分析画面';
    notify('已导入照片，正在更新模型手账');

    const newItem: PhotoItem = {
      id: `up_${crypto.randomUUID()}`,
      capturedAt,
      url: base64,
      title: file.name.replace(/\.[^.]+$/, ''),
      aspect,
      uploaderId: 'user_a',
      memberNote: noteText,
      groupName: assignedGroup,
      eventDate: capturedAt || '拍摄时间未提供',
      fileSavedTime: '刚刚',
      aiSummary: noteText,
      selectionReason: '用户导入的素材，画面分析在模型成页时执行',
      role: 'context',
      safeBlankPoint,
    };

    updateActiveProject((p) => ({
      ...p,
      photos: [...p.photos, newItem],
    }));
    updateActiveStoryline((s) => ({
      ...s,
      selectedPhotoIds: [...s.selectedPhotoIds, newItem.id],
    }));
  };

  const handleApplyNaturalLanguage = (cmd: string) => {
    const text = cmd.trim();
    if (!text) return;

    if (text.includes('一起做东西') || text.includes('共同')) {
      updateActiveProject((p) => ({ ...p, activeStorylineId: p.storylines[0].id }));
      updateActiveStoryline((s) => ({
        ...s,
        generatedTitle: '一起动手完成的周末纪念',
        generatedSubtitle: '挑颜料、涂釉色、举着成品合照，留下大家凑在一起的时光。',
      }));
      bumpTacit('共同过程');
    } else if (text.includes('合照') && text.includes('留')) {
      updateActiveProject((p) => ({
        ...p,
        photos: p.photos.map((ph) =>
          ph.role === 'finale' || ph.id === 'm6'
            ? { ...ph, isLocked: true, isMustKeep: true }
            : ph
        ),
      }));
      notify('已锁定合照为必留项');
    } else if (text.includes('留白') || text.includes('太满')) {
      setSpaciousMode(true);
      updateActiveStoryline((s) => ({
        ...s,
        doodles: s.doodles.slice(0, 1),
      }));
      bumpTacit('高留白');
    } else if (text.includes('保留贴纸') || text.includes('只改')) {
      updateActiveStoryline((s) => ({
        ...s,
        generatedSubtitle: '不用太多形容词，这一刻的快乐本身就已经很完整。',
      }));
      notify('已保留贴纸与图片位置，仅改写焦点短句');
    } else if (text.includes('不是同一个作品') || text.includes('解除')) {
      updateActiveProject((p) => ({
        ...p,
        evidences: p.evidences.filter((e) => e.relationType !== '疑似同一物件'),
        doubt: p.doubt ? { ...p.doubt, status: 'confirmed_different' } : undefined,
        storylines: p.storylines.map((s) =>
          s.id === p.activeStorylineId
            ? {
                ...s,
                layoutOrg: 'collection_grid',
                layoutLabel: '独立收集式图组',
                generatedSubtitle: '各自记录下的不同手作瞬间，独立成组也很有趣。',
              }
            : s
        ),
      }));
      notify('已解除作品关联，重排为独立收集式图组');
    } else {
      updateActiveStoryline((s) => ({
        ...s,
        generatedSubtitle: `按你的想法调整：“${text}”`,
      }));
      notify(`已应用：「${text}」`);
    }

    setNlInput('');
    setActiveDockPanel(null);
  };

  const handleUpdateMoodExpression = (mood: string) => {
    updateActiveProject((p) => ({ ...p, moodExpression: mood }));
    if (mood.includes('冒雨') || mood.includes('好笑')) {
      updateActiveStoryline((s) => ({
        ...s,
        generatedTitle: '冒雨赶路也很好笑的一天',
        generatedSubtitle: '本来想走文艺路线，结果一路踩水跑进咖啡馆，狼狈又开心。',
      }));
    } else if (mood.includes('手忙脚乱')) {
      updateActiveStoryline((s) => ({
        ...s,
        generatedTitle: '手忙脚乱但超好笑的市集下午',
        generatedSubtitle: '颜料沾了一手也无所谓，自己做的挂件怎么看都顺眼。',
      }));
    } else {
      updateActiveStoryline((s) => ({
        ...s,
        generatedSubtitle: `以「${mood}」的氛围重新整理了这一页。`,
      }));
    }
    notify(`已同步调整氛围：「${mood}」`);
  };

  const handleGachaReroll = () => {
    const nextSeed = gachaSeed + 1;
    setGachaSeed(nextSeed);
    const layouts = ['process_flow', 'multi_view', 'before_after', 'collection_grid'] as const;
    const layoutLabels = ['过程连接版式', '多视角主配图版式', '前后对比版式', '画廊高留白版式'] as const;
    const idx = nextSeed % layouts.length;
    setSpaciousMode(idx === 3 || idx === 1);
    updateActiveStoryline((s) => ({
      ...s,
      layoutOrg: layouts[idx],
      layoutLabel: layoutLabels[idx],
    }));
    notify(`已抽取灵感变体 #${nextSeed + 1}（${layoutLabels[idx]}），已锁定保留共同合照`);
  };

  const handleCreateNewProject = (title: string, isShared: boolean) => {
    const newId = `proj_${Date.now()}`;
    const photoId = `np_${Date.now()}`;
    const newProj: RecordProject = {
      id: newId,
      title,
      dateLabel: '今天',
      isShared,
      members: isShared ? ['user_a', 'user_b'] : ['user_a'],
      userIntent: '记录今天发生的小事',
      moodExpression: '轻松自然',
      activeStorylineId: 'sl_new',
      versionLabel: isShared ? '多人共记' : '个人记录',
      photos: [],
      evidences: [],
      storylines: [
        {
          id: 'sl_new',
          title: '今日日常',
          tag: '收集式',
          recommended: true,
          angleDesc: '按已有素材生成草稿',
          layoutOrg: 'collection_grid',
          layoutLabel: '收集式图组',
          moodTone: '轻松自然',
          moodColor: '#18181B',
          selectedPhotoIds: [],
          roleOverrides: {},
          generatedTitle: title,
          generatedSubtitle: '从这里开始记录，在「现场共拍」舱室补充更多照片。',
          photoCaptions: {},
          doodles: [],
        },
      ],
      stickers: [],
    };
    setProjects((prev) => [newProj, ...prev]);
    setActiveProjectId(newId);
    setActiveCabin('cabin2');
  };

  const hasPendingDoubt = activeProject.doubt?.status === 'pending';
  const hasOpenSheet =
    isLibraryOpen || isExportOpen || Boolean(cutoutPhoto) || isAlbumWheelOpen;

  const togglePhotoInJournal = (photoId: string) => {
    const exists = activeStoryline.selectedPhotoIds.includes(photoId);
    updateActiveStoryline((s) => ({
      ...s,
      selectedPhotoIds: exists
        ? s.selectedPhotoIds.filter((id) => id !== photoId)
        : [...s.selectedPhotoIds, photoId],
    }));
    notify(exists ? '已从当前手账移出该照片' : '已从专辑轮盘选入当前手账');
  };

  const setHeroPhotoInJournal = (photoId: string) => {
    updateActiveStoryline((s) => ({
      ...s,
      selectedPhotoIds: [photoId, ...s.selectedPhotoIds.filter((id) => id !== photoId)],
      roleOverrides: { ...s.roleOverrides, [photoId]: 'hero' },
    }));
    notify('已设为 C 位主图');
  };

  return (
    <div className="relative min-h-screen w-full bg-[#000000]/[0.03] text-[#1D1D1F]">
      <input
        ref={quickUploadRef}
        type="file"
        multiple
        accept="image/*"
        className="hidden"
        onChange={async (e) => {
          const files = Array.from(e.target.files ?? []).slice(0, Math.max(0, 20 - activeProject.photos.length));
          e.target.value = '';
          try { for (const file of files) await handleUploadRealPhoto(file); }
          catch (error) { notify(error instanceof Error ? error.message : '照片读取失败'); }
        }}
      />

      {/* Vaul-Style iOS Background Depth Scaling Wrapper */}
      <div
        style={{
          transition:
            'transform 420ms cubic-bezier(0.32, 0.72, 0, 1), border-radius 420ms cubic-bezier(0.32, 0.72, 0, 1), filter 420ms cubic-bezier(0.32, 0.72, 0, 1)',
        }}
        className={`min-h-screen w-full origin-top bg-[#F4F1EA] ${
          hasOpenSheet
            ? 'scale-[0.965] translate-y-1.5 overflow-hidden rounded-[22px] brightness-95 shadow-2xl'
            : ''
        }`}
      >
      {/* Scroll-Edge Top Fade Mask (Liquid Glass HIG: content dissolves beneath floating chrome) */}
      <div
        aria-hidden
        className="pointer-events-none fixed inset-x-0 top-0 z-30 h-20 bg-gradient-to-b from-[#F4F1EA] via-[#F4F1EA]/75 to-transparent"
      />

      {/* Floating iPadOS / macOS Liquid Glass Top Bar */}
      <header className="pointer-events-none fixed inset-x-0 top-3.5 z-40 px-4 sm:px-6">
        <div className="relative mx-auto flex max-w-[1360px] items-center justify-between gap-3">
          {/* Left Floating Pill: Brand + 4-Stage Segmented Control */}
          <div className="apple-glass-pill pointer-events-auto flex items-center gap-2 rounded-full py-1 pl-3.5 pr-1">
            <span className="shrink-0 font-serif text-xs font-bold tracking-tight text-[#1C1917]">
              拾页
            </span>
            <span className="hidden h-3 w-px bg-black/[0.10] sm:inline-block" />
            <nav className="flex items-center gap-0.5 overflow-x-auto">
              {CABIN_TABS.map((tab) => {
                const active = activeCabin === tab.id;
                return (
                  <button
                    key={tab.id}
                    onClick={() => setActiveCabin(tab.id)}
                    className={`apple-press relative whitespace-nowrap rounded-full px-3.5 py-1 text-xs font-medium ${
                      active ? 'text-[#1C1917]' : 'text-[#78716C] hover:text-[#1C1917]'
                    }`}
                  >
                    {active && (
                      <motion.span
                        layoutId="active-cabin-segment"
                        transition={{ type: 'spring', bounce: 0.14, duration: 0.38 }}
                        className="apple-segmented-thumb absolute inset-0 rounded-full"
                      />
                    )}
                    <span className="relative z-10">{tab.label}</span>
                  </button>
                );
              })}
            </nav>
          </div>

          {/* Top Dead-Center: True Single-Container iOS Dynamic Island */}
          <div className="pointer-events-auto hidden md:block md:absolute md:left-1/2 md:top-0 md:-translate-x-1/2">
            <DynamicIslandPill
              isExpanded={islandExpanded || Boolean(toastMsg)}
              onExpandedChange={(open) => {
                setIslandExpanded(open);
                if (!open) setToastMsg(null);
              }}
              compactContent={
                <span className="flex items-center gap-2 text-[11px]">
                  <span className="flex items-center -space-x-1">
                    {Object.values(TEAM_MEMBERS).map((m) => (
                      <span
                        key={m.id}
                        style={{ backgroundColor: m.avatarColor }}
                        className="h-2 w-2 rounded-full ring-1 ring-[#1C1917]"
                      />
                    ))}
                  </span>
                  <span className="tabular-nums font-medium">{tacitScore}%</span>
                </span>
              }
              expandedContent={
                <div className="flex flex-col gap-2.5">
                  <div className="flex items-center gap-2">
                    <span className="h-2 w-2 shrink-0 animate-pulse rounded-full bg-[#C86D51]" />
                    <span className="truncate text-xs font-medium">
                      {toastMsg || `${activeProject.title} · ${tacitScore}%`}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        setIsAlbumWheelOpen(true);
                        setIslandExpanded(false);
                        setToastMsg(null);
                      }}
                      className="apple-press rounded-full bg-white/15 px-2.5 py-0.5 text-[10px] font-medium text-[#FAF8F5] hover:bg-white/25"
                    >
                      相片集
                    </button>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        setActiveCabin('cabin3');
                        setIslandExpanded(false);
                        setToastMsg(null);
                      }}
                      className="apple-press rounded-full bg-[#C86D51] px-2.5 py-0.5 text-[10px] font-medium text-white hover:opacity-90"
                    >
                      视角
                    </button>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        setToastMsg(null);
                        setIslandExpanded(false);
                      }}
                      className="ml-auto rounded-full px-2 py-0.5 text-[10px] text-white/60 hover:text-white"
                    >
                      收起
                    </button>
                  </div>
                </div>
              }
            />
          </div>

          {/* Right Floating Pill: Contextual Actions */}
          <div className="apple-glass-pill pointer-events-auto flex items-center gap-1 rounded-full p-1">
            {activeCabin === 'cabin2' && (
              <button
                onClick={() => setIsLibraryOpen(true)}
                className="apple-press relative inline-flex h-8 w-8 items-center justify-center rounded-full text-[#78716C] hover:bg-black/[0.05] hover:text-[#1C1917]"
                aria-label="素材库"
              >
                <FolderOpen className="h-4 w-4" />
                {hasPendingDoubt && (
                  <span className="absolute right-1.5 top-1.5 h-1.5 w-1.5 rounded-full bg-[#C86D51]" />
                )}
              </button>
            )}
            <button
              onClick={() => setIsExportOpen(true)}
              className="apple-press rounded-full bg-[#1C1917] px-3.5 py-1.5 text-xs font-medium text-[#FAF8F5] shadow-xs hover:bg-[#292524]"
            >
              分享
            </button>
          </div>
        </div>
      </header>

      {/* Active Workspace Cabin (pt-16 clears the floating glass pills) */}
      <main className="w-full pt-16">
        <AnimatePresence mode="popLayout" initial={false}>
          <motion.div
            key={activeCabin}
            initial={{ opacity: 0, y: 6, filter: 'blur(3px)' }}
            animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
            exit={{ opacity: 0, y: -4, filter: 'blur(2px)' }}
            transition={{ duration: 0.22, ease: [0.25, 1, 0.5, 1] }}
          >
        {activeCabin === 'cabin1' && (
          <Cabin1Workbench
            project={activeProject}
            storyline={activeStoryline}
            onUploadRealPhoto={handleUploadRealPhoto}
            onSimulateCapture={() => {
              const simId = `sim_${Date.now()}`;
              const simPhoto: PhotoItem = {
                id: simId,
                url: '/photos/painting_detail.jpg',
                title: '补拍：小夏在桌前调色的侧影',
                aspect: 'portrait',
                uploaderId: 'user_b',
                memberNote: '刚帮小夏补拍了一张工作照',
                groupName: '一起制作',
                eventDate: '11月23日 15:10',
                fileSavedTime: '刚刚',
                aiSummary: '语乐补拍的小夏侧面工作瞬间',
                selectionReason: '响应下一镜导拍建议，补齐小夏出镜盲区',
                role: 'context',
              };
              updateActiveProject((p) => ({ ...p, photos: [...p.photos, simPhoto] }));
              updateActiveStoryline((s) => ({
                ...s,
                selectedPhotoIds: [...s.selectedPhotoIds, simId],
              }));
              notify('已从队友视角补拍并生长入当前活动');
            }}
            onRunRestoreInference={handleRunPyTorchInference}
            onAnswerDoubt={(status) => {
              updateActiveProject((p) => ({
                ...p,
                doubt: p.doubt ? { ...p.doubt, status } : undefined,
              }));
              notify(status === 'confirmed_same' ? '已确认同一作品，过程链已连接' : '已更新联系状态');
            }}
            onGoToCabin2={() => setActiveCabin('cabin2')}
            onSelectForJournal={togglePhotoInJournal}
            onSetHeroPhoto={setHeroPhotoInJournal}
            onOpenBrushCutout={(ph) => setCutoutPhoto(ph)}
            lastPixelReport={lastPixelReport}
          />
        )}

        {activeCabin === 'cabin2' && (
          <>
            {/* Morphing Storyline Pill above Artboard */}
            <div className="mx-auto flex max-w-[680px] items-center justify-between px-4 pt-5">
              <MorphingPopover
                isOpen={storyPopoverOpen}
                onOpenChange={setStoryPopoverOpen}
                triggerClassName="inline-flex items-center gap-2 rounded-full bg-black/[0.045] px-3.5 py-1.5 text-xs font-medium text-[#1C1917] hover:bg-black/[0.08]"
                trigger={
                  <>
                    <span>{activeStoryline.title}</span>
                    <ArrowLeftRight className="h-3.5 w-3.5 text-[#78716C]" />
                  </>
                }
                contentClassName="w-64 rounded-2xl p-2"
              >
                <div className="space-y-1">
                  {activeProject.storylines.map((sl) => {
                    const active = sl.id === activeProject.activeStorylineId;
                    return (
                      <button
                        key={sl.id}
                        onClick={() => {
                          updateActiveProject((p) => ({ ...p, activeStorylineId: sl.id }));
                          setSpaciousMode(false);
                          setStoryPopoverOpen(false);
                        }}
                        className={`apple-press flex w-full items-center justify-between rounded-xl px-3 py-2 text-left text-xs font-medium ${
                          active
                            ? 'bg-[#1C1917] text-[#FAF8F5]'
                            : 'text-[#1C1917] hover:bg-black/[0.05]'
                        }`}
                      >
                        <span>{sl.title}</span>
                        <span className="text-[10px] opacity-60">{sl.layoutLabel}</span>
                      </button>
                    );
                  })}
                </div>
              </MorphingPopover>
            </div>

            {workspaceReady && <PlogPageCanvas
              key={`${activeProject.id}/${activeStoryline.id}`}
              onSettingsChange={(settings) => updateActiveStoryline((story) => ({ ...story, modelSettings: settings }))}
              onExportReady={(renderer) => { journalExportRef.current = renderer; }}
              project={activeProject}
              storyline={activeStoryline}
              spaciousMode={spaciousMode}
              penActive={penActive}
              penColor={penColor}
              strokes={strokes}
              onAddStroke={(s) => {
                setStrokes((prev) => [...prev, s]);
                setRedoStack([]);
              }}
              onToggleLockPhoto={(photoId) =>
                updateActiveProject((p) => ({
                  ...p,
                  photos: p.photos.map((ph) =>
                    ph.id === photoId ? { ...ph, isLocked: !ph.isLocked } : ph
                  ),
                }))
              }
              onChangePhotoRole={(photoId, role: PhotoRole) =>
                updateActiveStoryline((s) => ({
                  ...s,
                  roleOverrides: { ...s.roleOverrides, [photoId]: role },
                }))
              }
              onChangePhotoAspect={(photoId, aspect) => {
                updateActiveProject((p) => ({
                  ...p,
                  photos: p.photos.map((ph) => (ph.id === photoId ? { ...ph, aspect } : ph)),
                }));
                notify(`已收口为标准 ${aspect === 'landscape' ? '16:10' : aspect === 'square' ? '1:1' : '3:4'} 规格`);
              }}
              onSwapCandidatePhoto={(photoId, candidateId) => {
                updateActiveStoryline((s) => ({
                  ...s,
                  selectedPhotoIds: s.selectedPhotoIds.map((id) =>
                    id === photoId ? candidateId : id
                  ),
                }));
                bumpTacit('视角替换');
              }}
              onOpenBrushCutout={(photo) => setCutoutPhoto(photo)}
              onUpdateText={(field, value) => {
                if (field === 'title') {
                  updateActiveStoryline((s) => ({ ...s, generatedTitle: value }));
                } else if (field === 'subtitle') {
                  updateActiveStoryline((s) => ({ ...s, generatedSubtitle: value }));
                } else {
                  updateActiveStoryline((s) => ({
                    ...s,
                    photoCaptions: { ...s.photoCaptions, [field]: value },
                  }));
                }
              }}
              onAddStyleSample={() => notify('已存入个人口吻风格样本')}
              onUpdateStickerPos={(stickerId, x, y) =>
                updateActiveProject((p) => ({
                  ...p,
                  stickers: p.stickers.map((stk) =>
                    stk.id === stickerId ? { ...stk, x, y } : stk
                  ),
                }))
              }
              onUpdateDoodlePos={(doodleId, x, y) =>
                updateActiveStoryline((s) => ({
                  ...s,
                  doodles: s.doodles.map((d) =>
                    d.id === doodleId ? { ...d, x, y } : d
                  ),
                }))
              }
              onUpdateStickerProps={(stickerId, patch) =>
                updateActiveProject((p) => ({
                  ...p,
                  stickers: p.stickers.map((stk) =>
                    stk.id === stickerId ? { ...stk, ...patch } : stk
                  ),
                }))
              }
              onDeleteSticker={(stickerId) =>
                updateActiveProject((p) => ({
                  ...p,
                  stickers: p.stickers.filter((stk) => stk.id !== stickerId),
                }))
              }
              onDeleteDoodle={(doodleId) =>
                updateActiveStoryline((s) => ({
                  ...s,
                  doodles: s.doodles.filter((d) => d.id !== doodleId),
                }))
              }
              onNotify={notify}
              gachaSeed={gachaSeed}
              onSaveFavoriteVariant={() => bumpTacit('版面抽卡')}
              hasAddedBtsSticker={hasAddedBtsSticker}
              hasGrownCandidNode={hasGrownCandidNode}
              onAddBtsSticker={() => {
                setHasAddedBtsSticker(true);
                updateActiveProject((p) => ({
                  ...p,
                  stickers: [
                    ...p.stickers,
                    {
                      id: `stk_bts_${Date.now()}`,
                      sourcePhotoId: 'm3',
                      label: '调色幕后',
                      imageUrl: '/photos/painting_detail.jpg',
                      x: 20,
                      y: 48,
                      scale: 0.9,
                      rotation: -6,
                      hasBorder: true,
                    },
                  ],
                }));
                bumpTacit('幕后花絮');
              }}
              onGrowCandidNode={() => {
                setHasGrownCandidNode(true);
                updateActiveStoryline((s) => ({
                  ...s,
                  selectedPhotoIds: s.selectedPhotoIds.includes('m3')
                    ? s.selectedPhotoIds
                    : [...s.selectedPhotoIds, 'm3'],
                }));
                bumpTacit('盲区生长');
              }}
            />}

            {/* Unified Expandable Liquid Glass Dock (Continuous Gaussian + Single-Vessel Morphing) */}
            <ExpandableGlassDock
              activePanelId={activeDockPanel}
              onClosePanel={() => setActiveDockPanel(null)}
              items={[
                {
                  id: 'add',
                  label: '添加照片',
                  icon: <Plus className="h-4 w-4" />,
                  active: activeDockPanel === 'add',
                  isPrimaryPlus: true,
                  onClick: () =>
                    setActiveDockPanel((p) => (p === 'add' ? null : 'add')),
                  panel: (
                    <div className="grid grid-cols-3 gap-2">
                      {[
                        {
                          label: '相册选图',
                          icon: Images,
                          color: '#1C1917',
                          action: () => {
                            setActiveDockPanel(null);
                            setIsAlbumWheelOpen(true);
                          },
                        },
                        {
                          label: '本地照片',
                          icon: Upload,
                          color: '#5F7A6E',
                          action: () => {
                            setActiveDockPanel(null);
                            quickUploadRef.current?.click();
                          },
                        },
                        {
                          label: '相机补拍',
                          icon: Camera,
                          color: '#C86D51',
                          action: () => {
                            setActiveDockPanel(null);
                            const simId = `sim_${Date.now()}`;
                            const simPhoto: PhotoItem = {
                              id: simId,
                              url: '/photos/painting_detail.jpg',
                              title: '补拍：小夏在桌前调色的侧影',
                              aspect: 'portrait',
                              uploaderId: 'user_b',
                              memberNote: '刚帮小夏补拍了一张工作照',
                              groupName: '一起制作',
                              eventDate: '11月23日 15:10',
                              fileSavedTime: '刚刚',
                              aiSummary: '语乐补拍的小夏侧面工作瞬间',
                              selectionReason: '响应下一镜导拍建议，补齐小夏出镜盲区',
                              role: 'context',
                            };
                            updateActiveProject((p) => ({ ...p, photos: [...p.photos, simPhoto] }));
                            updateActiveStoryline((s) => ({
                              ...s,
                              selectedPhotoIds: [...s.selectedPhotoIds, simId],
                            }));
                            notify('已从队友视角补拍并生长入当前活动');
                          },
                        },
                      ].map((src) => {
                        const SrcIcon = src.icon;
                        return (
                          <button
                            key={src.label}
                            onClick={src.action}
                            className="apple-press flex flex-col items-center gap-1.5 rounded-2xl bg-black/[0.035] py-3 text-xs font-medium text-[#1C1917] hover:bg-black/[0.06]"
                          >
                            <span
                              style={{ backgroundColor: src.color }}
                              className="flex h-8 w-8 items-center justify-center rounded-full text-white"
                            >
                              <SrcIcon className="h-4 w-4" />
                            </span>
                            <span>{src.label}</span>
                          </button>
                        );
                      })}
                    </div>
                  ),
                },
                {
                  id: 'ai',
                  label: 'AI 调优',
                  icon: <Sparkles className="h-4 w-4" />,
                  active: activeDockPanel === 'ai',
                  onClick: () =>
                    setActiveDockPanel((p) => (p === 'ai' ? null : 'ai')),
                  panel: (
                    <div>
                      <div className="mb-2 flex items-center justify-between text-xs font-semibold text-[#1C1917]">
                        <span>自然语言调整这一页</span>
                        <button onClick={() => setActiveDockPanel(null)}>
                          <X className="h-3.5 w-3.5 text-[#78716C]" />
                        </button>
                      </div>
                      <div className="mb-2.5 flex flex-wrap gap-1.5">
                        {NL_QUICK_PROMPTS.map((q) => (
                          <button
                            key={q}
                            onClick={() => handleApplyNaturalLanguage(q)}
                            className="apple-press rounded-full bg-black/[0.04] px-2.5 py-1 text-[11px] text-[#1C1917] hover:bg-[#1C1917] hover:text-[#FAF8F5]"
                          >
                            {q}
                          </button>
                        ))}
                      </div>
                      <form
                        onSubmit={(e) => {
                          e.preventDefault();
                          handleApplyNaturalLanguage(nlInput);
                        }}
                        className="flex items-center gap-2 rounded-full bg-black/[0.04] px-3 py-1.5"
                      >
                        <input
                          value={nlInput}
                          onChange={(e) => setNlInput(e.target.value)}
                          placeholder="输入你的调整想法..."
                          className="w-full bg-transparent text-xs focus:outline-none"
                          autoFocus
                        />
                        <button type="submit" className="rounded-full bg-[#1C1917] p-1 text-[#FAF8F5]">
                          <Send className="h-3 w-3" />
                        </button>
                      </form>
                    </div>
                  ),
                },
                {
                  id: 'doodle',
                  label: '手绘涂鸦',
                  icon: <PenTool className="h-4 w-4" />,
                  active: activeDockPanel === 'doodle' || penActive,
                  onClick: () =>
                    setActiveDockPanel((p) => (p === 'doodle' ? null : 'doodle')),
                  panel: (
                    <div>
                      <div className="mb-2 flex items-center justify-between text-xs font-semibold text-[#1C1917]">
                        <span>涂鸦与自由画笔</span>
                        <button onClick={() => setActiveDockPanel(null)}>
                          <X className="h-3.5 w-3.5 text-[#78716C]" />
                        </button>
                      </div>
                      <div className="mb-2.5 flex flex-wrap gap-1.5">
                        {(
                          [
                            { type: 'curved_arrow', label: '弯曲箭头', color: '#52525B' },
                            { type: 'brush_icon', label: '画笔线条', color: '#52525B' },
                            { type: 'stamp_done', label: '完成印章', color: '#3F3F46' },
                            { type: 'sparkle', label: '星芒', color: '#52525B' },
                          ] as const
                        ).map((item) => (
                          <button
                            key={item.type}
                            onClick={() => {
                              updateActiveStoryline((s) => ({
                                ...s,
                                doodles: [
                                  ...s.doodles,
                                  {
                                    id: `dd_${Date.now()}`,
                                    type: item.type,
                                    label: item.label,
                                    x: 30 + Math.random() * 40,
                                    y: 30 + Math.random() * 40,
                                    rotation: 0,
                                    color: item.color,
                                  },
                                ],
                              }));
                            }}
                            className="apple-press rounded-full bg-black/[0.04] px-2.5 py-1 text-[11px] text-[#1C1917] hover:bg-black/[0.08]"
                          >
                            {item.label}
                          </button>
                        ))}
                      </div>
                      <form
                        onSubmit={(e) => {
                          e.preventDefault();
                          if (!customDoodlePrompt.trim()) return;
                          updateActiveStoryline((s) => ({
                            ...s,
                            doodles: [
                              ...s.doodles,
                              {
                                id: `dd_${Date.now()}`,
                                type: 'custom_figure',
                                label: customDoodlePrompt.trim(),
                                x: 24 + Math.random() * 52,
                                y: 35 + Math.random() * 35,
                                rotation: 0,
                                color: '#27272A',
                              },
                            ],
                          }));
                          notify(`已生成涂鸦：${customDoodlePrompt.trim()}`);
                          setCustomDoodlePrompt('');
                        }}
                        className="mb-2.5 flex items-center gap-1.5 rounded-xl bg-black/[0.04] px-2.5 py-1.5"
                      >
                        <input
                          value={customDoodlePrompt}
                          onChange={(e) => setCustomDoodlePrompt(e.target.value)}
                          placeholder="描述想画的小装饰..."
                          className="w-full bg-transparent text-[11px] focus:outline-none"
                        />
                        <button
                          type="submit"
                          className="shrink-0 rounded-lg bg-[#1C1917] px-2 py-0.5 text-[10px] font-medium text-[#FAF8F5]"
                        >
                          生成
                        </button>
                      </form>
                      <div className="flex items-center justify-between border-t border-black/[0.06] pt-2">
                        <button
                          onClick={() => setPenActive((v) => !v)}
                          className={`apple-press rounded-full px-3 py-1 text-[11px] font-medium ${
                            penActive ? 'bg-[#1C1917] text-[#FAF8F5]' : 'bg-black/[0.05] text-[#1C1917]'
                          }`}
                        >
                          {penActive ? '画笔绘制中' : '开启画笔'}
                        </button>
                        <div className="flex items-center gap-1.5">
                          {['#1C1917', '#C86D51', '#5F7A6E', '#7C6F64'].map((c) => (
                            <button
                              key={c}
                              onClick={() => setPenColor(c)}
                              style={{ backgroundColor: c }}
                              className={`h-4 w-4 rounded-full ${
                                penColor === c ? 'ring-2 ring-[#1C1917] ring-offset-1' : ''
                              }`}
                            />
                          ))}
                          <button
                            onClick={() => {
                              if (strokes.length === 0) return;
                              const last = strokes[strokes.length - 1];
                              setRedoStack((r) => [...r, last]);
                              setStrokes((s) => s.slice(0, -1));
                            }}
                            className="p-1 text-[#78716C] hover:text-[#1C1917]"
                          >
                            <Undo2 className="h-3.5 w-3.5" />
                          </button>
                          <button
                            onClick={() => {
                              if (redoStack.length === 0) return;
                              const next = redoStack[redoStack.length - 1];
                              setStrokes((s) => [...s, next]);
                              setRedoStack((r) => r.slice(0, -1));
                            }}
                            className="p-1 text-[#78716C] hover:text-[#1C1917]"
                          >
                            <Redo2 className="h-3.5 w-3.5" />
                          </button>
                          <button
                            onClick={() => {
                              setStrokes([]);
                              setRedoStack([]);
                            }}
                            className="p-1 text-[#C86D51]"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                    </div>
                  ),
                },
                {
                  id: 'cutout',
                  label: '画笔抠图',
                  icon: <Scissors className="h-4 w-4" />,
                  active: Boolean(cutoutPhoto),
                  onClick: () => {
                    setActiveDockPanel(null);
                    const target =
                      activeProject.photos.find((p) => p.role === 'detail') ||
                      activeProject.photos[0];
                    if (target) setCutoutPhoto(target);
                  },
                },
                {
                  id: 'reroll',
                  label: '换一版排版',
                  icon: <ArrowLeftRight className="h-4 w-4" />,
                  active: false,
                  onClick: () => {
                    setActiveDockPanel(null);
                    handleGachaReroll();
                  },
                },
              ]}
            />
          </>
        )}

        {activeCabin === 'cabin3' && (
          <Cabin3EgoAndVideo
            project={activeProject}
            storyline={activeStoryline}
            onApplyToJournal={(title, subtitle, heroPhotoId) => {
              updateActiveStoryline((s) => ({
                ...s,
                generatedTitle: title,
                generatedSubtitle: subtitle,
                selectedPhotoIds: [
                  heroPhotoId,
                  ...s.selectedPhotoIds.filter((id) => id !== heroPhotoId),
                ],
                roleOverrides: { ...s.roleOverrides, [heroPhotoId]: 'hero' },
              }));
              setActiveCabin('cabin2');
              notify('已同步该主角视角到手账页');
            }}
            onPublishVersion={() =>
              updateActiveProject((p) => ({
                ...p,
                versionLabel: '已发布成品 (保护锁定项)',
              }))
            }
          />
        )}

        {activeCabin === 'cabin4' && (
          <Cabin4MemoryAndLab
            projects={projects}
            onSelectProject={(pid) => {
              setActiveProjectId(pid);
              setSpaciousMode(false);
              setActiveCabin('cabin2');
            }}
            onCreateNewProject={handleCreateNewProject}
          />
        )}
          </motion.div>
        </AnimatePresence>
      </main>
      </div>

      {/* Slide-over Library Drawer in Cabin 2 */}
      <AnimatePresence>
        {isLibraryOpen && (
          <div className="fixed inset-0 z-50 flex">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.25, ease: [0.32, 0.72, 0, 1] }}
              onClick={() => setIsLibraryOpen(false)}
              className="fixed inset-0 bg-black/25 backdrop-blur-[2px]"
            />
            <motion.div
              initial={{ x: -380 }}
              animate={{ x: 0 }}
              exit={{ x: -380 }}
              transition={{ type: 'spring', bounce: 0, duration: 0.38 }}
              className="relative z-10 h-full w-full max-w-[380px]"
            >
              <StoryAndEvidenceSidebar
                project={activeProject}
                onClose={() => setIsLibraryOpen(false)}
                onSelectStoryline={(slId) => {
                  updateActiveProject((p) => ({ ...p, activeStorylineId: slId }));
                  setSpaciousMode(false);
                  notify('已切换故事线');
                }}
                onUpdateIntent={(intent) =>
                  updateActiveProject((p) => ({ ...p, userIntent: intent }))
                }
                onUpdateMoodExpression={handleUpdateMoodExpression}
                onAnswerDoubt={(status) => {
                  updateActiveProject((p) => ({
                    ...p,
                    doubt: p.doubt ? { ...p.doubt, status } : undefined,
                  }));
                  if (status === 'confirmed_different') {
                    handleApplyNaturalLanguage('这两张不是同一个作品。');
                  } else if (status === 'confirmed_same') {
                    notify('已确认同一件作品，过程证据链已连接');
                  }
                }}
                onRemoveEvidence={(evId) => {
                  updateActiveProject((p) => ({
                    ...p,
                    evidences: p.evidences.filter((e) => e.id !== evId),
                  }));
                  notify('已解除该关联线索');
                }}
                onToggleMustKeep={(photoId) =>
                  updateActiveProject((p) => ({
                    ...p,
                    photos: p.photos.map((ph) =>
                      ph.id === photoId
                        ? { ...ph, isMustKeep: !ph.isMustKeep, isLocked: !ph.isMustKeep }
                        : ph
                    ),
                  }))
                }
                onMovePhotoGroup={(photoId, newGroup) => {
                  updateActiveProject((p) => ({
                    ...p,
                    photos: p.photos.map((ph) =>
                      ph.id === photoId ? { ...ph, groupName: newGroup } : ph
                    ),
                  }));
                  notify(`已移动到片段「${newGroup}」`);
                }}
                onMergeGroup={(groupName) => {
                  const groups = Array.from(new Set(activeProject.photos.map((p) => p.groupName)));
                  const idx = groups.indexOf(groupName);
                  if (idx <= 0) return;
                  const targetGroup = groups[idx - 1];
                  updateActiveProject((p) => ({
                    ...p,
                    photos: p.photos.map((ph) =>
                      ph.groupName === groupName ? { ...ph, groupName: targetGroup } : ph
                    ),
                  }));
                  notify(`已将「${groupName}」合并到「${targetGroup}」`);
                }}
                onUpdatePhotoNote={(photoId, note) => {
                  updateActiveProject((p) => ({
                    ...p,
                    photos: p.photos.map((ph) =>
                      ph.id === photoId ? { ...ph, memberNote: note } : ph
                    ),
                  }));
                }}
                onToggleShareScope={(photoId) => {
                  updateActiveProject((p) => ({
                    ...p,
                    photos: p.photos.map((ph) =>
                      ph.id === photoId
                        ? {
                            ...ph,
                            shareScope: ph.shareScope === 'team_only' ? 'public' : 'team_only',
                          }
                        : ph
                    ),
                  }));
                }}
                onRunPyTorchInference={handleRunPyTorchInference}
                inferenceStatus={inferenceStatus}
                onUploadPhotos={async (files) => {
                  for (const f of Array.from(files)) {
                    await handleUploadRealPhoto(f);
                  }
                }}
              />
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* Modals */}
      <BrushCutoutModal
        photo={cutoutPhoto}
        onClose={() => setCutoutPhoto(null)}
        onSaveSticker={(photoId, label, imageUrl, hasBorder) => {
          updateActiveProject((p) => ({
            ...p,
            stickers: [
              ...p.stickers,
              {
                id: `stk_${Date.now()}`,
                sourcePhotoId: photoId,
                label,
                imageUrl,
                x: 72,
                y: 44,
                scale: 1,
                rotation: -4,
                hasBorder,
              },
            ],
          }));
          notify(`已生成「${label}」透明轮廓贴纸`);
        }}
      />

      <PrivacyExportModal
        renderPage={(options) => {
          if (!journalExportRef.current) return Promise.reject(new Error('请先在手账页生成一版，再分享。'));
          return journalExportRef.current(options);
        }}
        isOpen={isExportOpen}
        project={activeProject}
        storyline={activeStoryline}
        onClose={() => setIsExportOpen(false)}
        onSaveToBookshelf={async () => {
          if (!journalExportRef.current) throw Error('请先在手账页生成一版');
          const savedPreview = await journalExportRef.current({ onlyPublicPhotos: false, hideMemberNotes: false });
          updateActiveStoryline(story => ({ ...story, savedPreview }));
          setIsExportOpen(false);
          setActiveCabin('cabin4');
        }}
        onPublishVersion={() => {
          updateActiveProject((p) => ({
            ...p,
            versionLabel: '已发布成品 (保护锁定项)',
          }));
        }}
      />
      <AppleAlbumCarouselModal
        isOpen={isAlbumWheelOpen}
        photos={activeProject.photos}
        storyline={activeStoryline}
        onClose={() => setIsAlbumWheelOpen(false)}
        onSelectForJournal={togglePhotoInJournal}
        onSetHeroPhoto={setHeroPhotoInJournal}
        onToggleMustKeep={(photoId) =>
          updateActiveProject((p) => ({
            ...p,
            photos: p.photos.map((ph) =>
              ph.id === photoId
                ? { ...ph, isMustKeep: !ph.isMustKeep, isLocked: !ph.isMustKeep }
                : ph
            ),
          }))
        }
        onOpenBrushCutout={(ph) => setCutoutPhoto(ph)}
      />
    </div>
  );
}

export default App;
