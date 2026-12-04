import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Download, Loader2, Palette, RefreshCw, ChevronLeft, ChevronRight } from 'lucide-react';
import { balancedPages } from '../../shared/plogLayout.mjs';
import type { DepthMode } from '../../shared/depthPop.mjs';
import { renderOfflinePlog, type OfflineResult, type Carrier } from '../offline/offlinePlogEngine';
import { AppearancePicker, CraftSheet, DepthPicker, EvidenceChip } from '../components/AppleCraftControls';
import { PlogPageCanvas, type PlogPageCanvasProps } from '../legacy/components/PlogPageCanvas';
import type { PhotoItem } from '../legacy/types/shiye';

export interface JournalExportOptions { onlyPublicPhotos: boolean; hideMemberNotes: boolean }
interface Props extends PlogPageCanvasProps {
  onExportReady: (renderer: ((options: JournalExportOptions) => Promise<string>) | null) => void;
  onSettingsChange: (settings: NonNullable<Props['storyline']['modelSettings']>) => void;
}
interface PageResult extends OfflineResult { engine: string }
interface Generation {
  photos: PhotoItem[]; intent: string; theme: string; carrier: Carrier; depth: DepthMode;
  locked: boolean; variation: number; page: number; pageCount: number;
}

// Serialize local model work so quick edits cannot race model sessions or freeze the UI.
let pending: Promise<unknown> = Promise.resolve();
let backendReady: Promise<boolean> | undefined;
const pagesCache = new Map<string, PageResult>();

async function hasBackend() {
  backendReady ??= (async () => {
    try {
      const response = await fetch('/api/health', { signal: AbortSignal.timeout(1800) });
      if (!response.ok) return false;
      const data = await response.json();
      return data.status === 'ok' && Object.values(data.models ?? {}).length >= 5 &&
        Object.values(data.models).every((model: any) => model.loaded);
    } catch { return false; }
  })();
  return backendReady;
}

async function generatePage(input: Generation): Promise<PageResult> {
  const key = JSON.stringify(input);
  const cached = pagesCache.get(key);
  if (cached) return cached;
  const task = pending.catch(() => undefined).then(async () => {
    const already = pagesCache.get(key);
    if (already) return already;
    let result: PageResult;
    if (await hasBackend()) {
      const response = await fetch('/api/plog_v4', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        signal: AbortSignal.timeout(120000),
        body: JSON.stringify({
          photos: input.photos.map(photo => ({ id: photo.id, url: photo.url })),
          userIntent: input.intent, themeKey: input.locked ? input.theme : undefined,
          carrierMode: input.carrier, depthPopMode: input.depth,
          variationSeed: input.variation, pageIndex: input.page, pageCount: input.pageCount,
        }),
      });
      const data = await response.json();
      if (!response.ok || !data.selected) throw Error(data.error || 'V6.1 后台生成失败');
      const selected = data.selected;
      result = {
        imageUrl: selected.imageUrl, engine: 'V6.1 服务端模型',
        report: {
          ...selected.report, theme: selected.themeKey, carrierMode: selected.carrierMode,
          selectedCriticScore: selected.criticScore,
          faceOcclusionRate: selected.faceOcclusionRate,
        },
      };
    } else {
      const local = await renderOfflinePlog(input.photos.map(photo => photo.url), input.theme,
        input.carrier, input.intent, {
          themeLocked: input.locked, carrierLocked: true, depthPopMode: input.depth,
          captureTimes: input.photos.flatMap(photo => photo.capturedAt ? [photo.capturedAt] : []),
          mirror: Boolean(input.variation % 2), paletteVariant: Math.floor(input.variation / 2) % 3,
          pageIndex: input.page, pageCount: input.pageCount,
        });
      result = { ...local, engine: 'V6.1 浏览器本地模型' };
    }
    pagesCache.set(key, result);
    if (pagesCache.size > 12) pagesCache.delete(pagesCache.keys().next().value!);
    return result;
  });
  pending = task;
  return task;
}

async function imageFrom(url: string) {
  const image = new Image();
  image.src = url;
  await image.decode();
  return image;
}

// Export the same generated page and user overlays, rather than a separate text-only layout.
async function composeExport(result: PageResult, board: HTMLElement, props: Props, excluded: Set<string>) {
  const canvas = document.createElement('canvas');
  canvas.width = 1800; canvas.height = 2400;
  const context = canvas.getContext('2d')!;
  context.drawImage(await imageFrom(result.imageUrl), 0, 0, 1800, 2400);
  const boardWidth = board.getBoundingClientRect().width;
  if (!boardWidth) throw Error('请打开手账页后再导出');
  for (const sticker of props.project.stickers) {
    if (excluded.has(sticker.sourcePhotoId)) continue;
    const element = Array.from(board.querySelectorAll<HTMLElement>('[data-journal-sticker]'))
      .find(item => item.dataset.journalSticker === sticker.id);
    const image = await imageFrom(sticker.imageUrl);
    const width = (element?.offsetWidth ?? 128) / boardWidth * 1800 * (sticker.scale || 1);
    const height = width * image.naturalHeight / image.naturalWidth;
    context.save();
    context.translate(sticker.x / 100 * 1800, sticker.y / 100 * 2400);
    context.rotate(sticker.rotation * Math.PI / 180);
    context.shadowColor = '#00000030'; context.shadowBlur = 10;
    if (sticker.hasBorder) {
      context.filter = 'drop-shadow(3px 0 white) drop-shadow(-3px 0 white) drop-shadow(0 3px white) drop-shadow(0 -3px white)';
    }
    context.drawImage(image, -width / 2, -height / 2, width, height);
    context.restore();
  }
  // The visible SVGs include the original application's editable doodles.
  for (const element of board.querySelectorAll<HTMLElement>('[data-journal-doodle]')) {
    const doodle = props.storyline.doodles.find(item => item.id === element.dataset.journalDoodle);
    const svg = element.querySelector('svg');
    if (!doodle || !svg) continue;
    const copy = svg.cloneNode(true) as SVGElement;
    copy.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
    copy.setAttribute('width', String(svg.clientWidth));
    copy.setAttribute('height', String(svg.clientHeight));
    const src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(new XMLSerializer().serializeToString(copy));
    const image = await imageFrom(src);
    const width = svg.clientWidth / boardWidth * 1800;
    const height = svg.clientHeight / boardWidth * 1800;
    context.save();
    context.translate(doodle.x / 100 * 1800, doodle.y / 100 * 2400);
    context.rotate(doodle.rotation * Math.PI / 180);
    context.drawImage(image, -width / 2, -height / 2, width, height);
    context.restore();
  }
  context.save(); context.scale(1.8, 2.4);
  for (const stroke of props.strokes) {
    if (!stroke.points.length) continue;
    context.beginPath(); context.strokeStyle = stroke.color; context.lineWidth = stroke.width;
    context.lineCap = 'round'; context.lineJoin = 'round';
    stroke.points.forEach((point, index) => index ? context.lineTo(point.x, point.y) : context.moveTo(point.x, point.y));
    context.stroke();
  }
  context.restore();
  return canvas.toDataURL('image/png');
}

export function ModelJournalCanvas(props: Props) {
  const saved = props.storyline.modelSettings;
  const [theme, setTheme] = useState(saved?.theme ?? 'warm_paper');
  const [themeLocked, setThemeLocked] = useState(saved?.locked ?? false);
  const [carrier, setCarrier] = useState<Carrier>(saved?.carrier ?? 'bare');
  const [depth, setDepth] = useState<DepthMode>(saved?.depth ?? 'auto');
  const [page, setPage] = useState(saved?.page ?? 0);
  const [variation, setVariation] = useState(saved?.variation ?? 0);
  const [intent, setIntent] = useState(saved?.intent ?? props.project.userIntent ?? '');
  const [draft, setDraft] = useState(intent);
  const [appearance, setAppearance] = useState(false);
  const [editing, setEditing] = useState(false);
  const [result, setResult] = useState<PageResult>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const requestId = useRef(0);
  const root = useRef<HTMLDivElement>(null);
  const selected = [...new Set(props.storyline.selectedPhotoIds)].flatMap(id =>
    props.project.photos.filter(photo => photo.id === id));
  const pages = balancedPages(selected) as PhotoItem[][];
  const currentPage = Math.min(page, Math.max(0, pages.length - 1));
  const photos = pages[currentPage] ?? [];
  const generation: Generation = {
    photos, intent, theme, carrier, depth, locked: themeLocked,
    variation: variation + (props.gachaSeed ?? 0), page: currentPage, pageCount: Math.max(1, pages.length),
  };
  const generationKey = JSON.stringify(generation);
  const settingsKey = JSON.stringify({ theme, locked: themeLocked, carrier, depth, intent, variation, page: currentPage });
  useEffect(() => {
    props.onSettingsChange(JSON.parse(settingsKey));
  }, [settingsKey]);
  useEffect(() => {
    const token = ++requestId.current;
    setResult(undefined); setError('');
    if (photos.length < 2) { setBusy(false); return; }
    setBusy(true);
    // Debounce rapid typing/selection changes before expensive model inference.
    const timer = setTimeout(() => {
      void generatePage(generation).then(next => {
        if (token === requestId.current) setResult(next);
      }).catch(reason => {
        if (token === requestId.current) setError(reason instanceof Error ? reason.message : '生成失败');
      }).finally(() => { if (token === requestId.current) setBusy(false); });
    }, 250);
    return () => { clearTimeout(timer); requestId.current++; };
  }, [generationKey]);

  const exportPage = useCallback(async (options: JournalExportOptions) => {
    if (busy || !result) throw Error('请等待当前页面生成完成');
    if (editing) throw Error('请切回 AI 成页，再导出生成的手账');
    const excluded = new Set(selected.filter(photo => options.onlyPublicPhotos && photo.shareScope === 'team_only').map(photo => photo.id));
    const allowed = photos.filter(photo => !excluded.has(photo.id));
    if (allowed.length < 2) throw Error('当前页移除私密照片后不足两张，请调整分享范围或选图');
    const safeResult = excluded.size || options.hideMemberNotes
      ? await generatePage({ ...generation, photos: allowed, intent: options.hideMemberNotes ? '' : intent })
      : result;
    const board = root.current?.querySelector<HTMLElement>('.merged-generated-board');
    if (!board) throw Error('请先打开手账页，再导出');
    return composeExport(safeResult, board, props, excluded);
  }, [generationKey, result, busy, editing, props.strokes, props.project.stickers, props.storyline.doodles]);
  useEffect(() => {
    props.onExportReady(exportPage);
    return () => props.onExportReady(null);
  }, [exportPage]);

  async function download() {
    try {
      const url = await exportPage({ onlyPublicPhotos: true, hideMemberNotes: false });
      const link = document.createElement('a'); link.href = url;
      link.download = `${props.project.title}-${currentPage + 1}-拾页.png`; link.click();
    } catch (reason) { props.onNotify(reason instanceof Error ? reason.message : '导出失败'); }
  }

  const report = result?.report;
  return <section ref={root} className="merged-journal" aria-label="V6.1 模型手账" aria-busy={busy} data-theme={report?.theme}>
    <div className="merged-toolbar apple-glass-pill">
      <div className="merged-view-switch" role="group" aria-label="手账视图">
        <button aria-pressed={!editing} onClick={() => setEditing(false)}>AI 成页</button>
        <button aria-pressed={editing} onClick={() => setEditing(true)}>素材编辑</button>
      </div>
      <div className="merged-actions">
        <button aria-label="主题与排版" onClick={() => setAppearance(true)}><Palette size={16}/><span>风格</span></button>
        <button aria-label="模型重新生成" disabled={busy || photos.length < 2} onClick={() => setVariation(value => value + 1)}><RefreshCw size={16} className={busy ? 'animate-spin' : ''}/><span>换一版</span></button>
        <button aria-label="导出模型手账" disabled={busy || !result || editing} onClick={() => void download()}><Download size={16}/><span>导出</span></button>
      </div>
    </div>
    <form className="merged-intent" onSubmit={event => { event.preventDefault(); if (intent === draft) setVariation(value => value + 1); else setIntent(draft); }}>
      <input aria-label="手账记录背景" placeholder="补一句背景或心情，让这一页更像你的记录" value={draft} maxLength={110} onChange={event => setDraft(event.target.value)}/>
      <button disabled={busy || photos.length < 2} type="submit">生成</button>
    </form>
    {pages.length > 1 && <nav className="merged-pagination" aria-label="手账分页">
      <button aria-label="上一页手账" disabled={busy || currentPage === 0} onClick={() => setPage(currentPage - 1)}><ChevronLeft size={16}/></button>
      <span>第 {currentPage + 1} / {pages.length} 页 · 当前 {photos.length} 张照片</span>
      <button aria-label="下一页手账" disabled={busy || currentPage === pages.length - 1} onClick={() => setPage(currentPage + 1)}><ChevronRight size={16}/></button>
    </nav>}
    {!editing && !result && <div className="merged-placeholder" aria-live="polite">
      {busy ? <><Loader2 size={28} className="animate-spin"/><h2>正在用 V6.1 模型设计这一页</h2><p>读取画面与人脸，生成候选版式，再由审美模型选优。</p></>
        : error ? <><h2>这一版暂时没有生成成功</h2><p role="alert">{error}</p><button onClick={() => setVariation(value => value + 1)}>重试</button></>
        : <><h2>选两张以上照片，开始记录</h2><p>从上方素材库选择，或到「现场」上传自己的照片。</p></>}
    </div>}
    {(editing || result) && <PlogPageCanvas {...props} generatedBackground={editing ? undefined : result?.imageUrl}/>}
    {report && !editing && <div className="merged-engine-status">
      <span>{result?.engine} · {report.candidateScores?.length ?? '多'} 个候选</span>
      <EvidenceChip contrast={report.minLowerDecileContrast ?? 0} faceRate={report.faceOcclusionRate ?? 0}
        overlap={(report.journalPhotoOverlapCount ?? 0) + (report.notePhotoOverlapCount ?? 0)}
        rows={[
          ['生成引擎', result?.engine ?? ''],
          ['审美模型评分', report.selectedCriticScore?.toFixed(2) ?? '未提供'],
          ['画面标签', report.sceneConcepts?.map(item => item.label).join(' / ') || '未达到识别阈值'],
          ['检测到的人脸', String(report.detectedFaces ?? report.faces?.length ?? 0)],
          ['执行模型', report.modelsExecuted?.join('、') || '服务端返回'],
          ['生成耗时', report.renderMs ? `${(report.renderMs / 1000).toFixed(2)} 秒` : '服务端处理'],
        ]} explanation="评分是模型选优依据。生成底图上可以继续添加贴纸和手绘。"/>
    </div>}
    <CraftSheet open={appearance} onClose={() => setAppearance(false)} title="主题与排版">
      <AppearancePicker offline theme={report?.theme ?? theme} carrier={carrier} busy={busy}
        onTheme={value => { setTheme(value); setThemeLocked(true); }} onCarrier={value => setCarrier(value as Carrier)}>
        <DepthPicker value={depth} busy={busy} onChange={setDepth}/>
      </AppearancePicker>
      <button className="merged-auto-theme" onClick={() => { setThemeLocked(false); setVariation(value => value + 1); }} disabled={busy}>让模型自动选主题</button>
    </CraftSheet>
  </section>;
}
