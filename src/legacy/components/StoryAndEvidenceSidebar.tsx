import React, { useRef, useState } from 'react';
import { X, Check, Plus, Cpu } from 'lucide-react';
import { RecordProject } from '../types/shiye';
import { TEAM_MEMBERS } from '../data/mock_activity';

interface StoryAndEvidenceSidebarProps {
  project: RecordProject;
  onSelectStoryline: (storylineId: string) => void;
  onUpdateIntent: (intent: string) => void;
  onUpdateMoodExpression: (mood: string) => void;
  onAnswerDoubt: (status: 'confirmed_same' | 'confirmed_different' | 'skipped') => void;
  onRemoveEvidence: (evidenceId: string) => void;
  onToggleMustKeep: (photoId: string) => void;
  onMovePhotoGroup: (photoId: string, newGroup: string) => void;
  onMergeGroup: (groupName: string) => void;
  onUpdatePhotoNote: (photoId: string, note: string) => void;
  onToggleShareScope: (photoId: string) => void;
  onRunPyTorchInference: () => Promise<void>;
  inferenceStatus: string | null;
  onUploadPhotos: (files: FileList) => void;
  onClose?: () => void;
}

export const StoryAndEvidenceSidebar: React.FC<StoryAndEvidenceSidebarProps> = ({
  project,
  onSelectStoryline,
  onUpdateIntent,
  onUpdateMoodExpression,
  onAnswerDoubt,
  onRemoveEvidence,
  onToggleMustKeep,
  onMovePhotoGroup,
  onMergeGroup,
  onUpdatePhotoNote,
  onToggleShareScope,
  onRunPyTorchInference,
  inferenceStatus,
  onUploadPhotos,
  onClose,
}) => {
  const [activeTab, setActiveTab] = useState<'photos' | 'story' | 'evidence'>('photos');
  const [selectedPhotoId, setSelectedPhotoId] = useState<string>(project.photos[0]?.id || '');
  const [moodDraft, setMoodDraft] = useState(project.moodExpression);
  const [isInferring, setIsInferring] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const selectedPhoto =
    project.photos.find((p) => p.id === selectedPhotoId) || project.photos[0];
  const groups = Array.from(new Set(project.photos.map((p) => p.groupName)));

  return (
    <aside className="flex h-full w-full max-w-[380px] flex-col border-r border-black/[0.08] bg-[#F7F7F5] text-[#18181B]">
      {/* Header */}
      <div className="flex items-center justify-between px-5 pb-3 pt-4">
        <h2 className="text-[15px] font-semibold tracking-tight text-[#18181B]">
          {project.title}
        </h2>
        {onClose && (
          <button
            onClick={onClose}
            className="flex h-7 w-7 items-center justify-center rounded-lg text-zinc-500 transition hover:bg-zinc-200/70 hover:text-[#18181B]"
            aria-label="关闭"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* Segmented Control (Ink-only Chrome) */}
      <div className="px-5 pb-3">
        <div className="grid grid-cols-3 rounded-lg bg-zinc-200/70 p-0.5 text-[12px] font-medium">
          <button
            onClick={() => setActiveTab('photos')}
            className={`rounded-[6px] py-1.5 transition ${
              activeTab === 'photos'
                ? 'bg-white text-[#18181B] shadow-sm'
                : 'text-zinc-600 hover:text-[#18181B]'
            }`}
          >
            照片 ({project.photos.length})
          </button>
          <button
            onClick={() => setActiveTab('story')}
            className={`rounded-[6px] py-1.5 transition ${
              activeTab === 'story'
                ? 'bg-white text-[#18181B] shadow-sm'
                : 'text-zinc-600 hover:text-[#18181B]'
            }`}
          >
            故事线 ({project.storylines.length})
          </button>
          <button
            onClick={() => setActiveTab('evidence')}
            className={`rounded-[6px] py-1.5 transition ${
              activeTab === 'evidence'
                ? 'bg-white text-[#18181B] shadow-sm'
                : 'text-zinc-600 hover:text-[#18181B]'
            }`}
          >
            线索 ({project.evidences.length})
            {project.doubt?.status === 'pending' && (
              <span className="ml-1 inline-block h-1.5 w-1.5 rounded-full bg-[#18181B] align-middle" />
            )}
          </button>
        </div>
      </div>

      {/* Scrollable Body */}
      <div className="flex-1 overflow-y-auto px-5 pb-24 pt-1">
        {/* TAB 1: GROUPED PHOTO POOL + INSPECTOR */}
        {activeTab === 'photos' && (
          <div className="space-y-5">
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept="image/*"
              className="hidden"
              onChange={(e) => {
                if (e.target.files && e.target.files.length > 0) {
                  onUploadPhotos(e.target.files);
                }
              }}
            />

            <div className="flex items-center justify-between">
              <span className="text-[12px] text-zinc-500">按活动片段整理</span>
              <button
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex items-center gap-1 rounded-md border border-black/[0.08] bg-white px-2.5 py-1 text-[12px] font-medium text-[#18181B] transition hover:bg-zinc-50"
              >
                <Plus className="h-3.5 w-3.5" />
                补充照片
              </button>
            </div>

            {groups.map((grp, grpIdx) => {
              const items = project.photos.filter((p) => p.groupName === grp);
              return (
                <div key={grp} className="space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-[12px] font-medium text-zinc-500">{grp}</span>
                    {grpIdx > 0 && (
                      <button
                        onClick={() => onMergeGroup(grp)}
                        className="text-[11px] text-zinc-400 hover:text-[#18181B]"
                      >
                        合并到上一片段
                      </button>
                    )}
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    {items.map((p) => {
                      const isSelected = selectedPhoto?.id === p.id;
                      return (
                        <button
                          key={p.id}
                          onClick={() => setSelectedPhotoId(p.id)}
                          className={`relative aspect-square overflow-hidden rounded-lg bg-zinc-200 transition ${
                            isSelected ? 'ring-2 ring-[#18181B] ring-offset-1' : 'hover:opacity-90'
                          }`}
                        >
                          <img src={p.url} alt={p.title} className="h-full w-full object-cover" />
                          {p.isMustKeep && (
                            <span className="absolute right-1.5 top-1.5 flex h-4 w-4 items-center justify-center rounded-full bg-[#18181B] text-white">
                              <Check className="h-2.5 w-2.5 stroke-[2.5]" />
                            </span>
                          )}
                        </button>
                      );
                    })}
                  </div>
                </div>
              );
            })}

            {/* Selected Photo Inspector */}
            {selectedPhoto && (
              <div className="rounded-xl border border-black/[0.08] bg-white p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-[13px] font-semibold text-[#18181B]">
                    {selectedPhoto.title}
                  </span>
                  <span className="text-[11px] text-zinc-400">
                    {TEAM_MEMBERS[selectedPhoto.uploaderId].name}
                  </span>
                </div>

                <div>
                  <label className="mb-1 block text-[11px] text-zinc-400">成员备注</label>
                  <input
                    type="text"
                    value={selectedPhoto.memberNote || ''}
                    onChange={(e) => onUpdatePhotoNote(selectedPhoto.id, e.target.value)}
                    placeholder="添加一句备注..."
                    className="w-full rounded-lg border border-black/[0.08] bg-zinc-50 px-2.5 py-1.5 text-[12px] text-[#18181B] focus:border-[#18181B] focus:bg-white focus:outline-none"
                  />
                </div>

                <div className="space-y-1.5 border-t border-black/[0.06] pt-3 text-[12px]">
                  <div className="flex items-center justify-between">
                    <span className="text-zinc-400">所属片段</span>
                    <select
                      value={selectedPhoto.groupName}
                      onChange={(e) => onMovePhotoGroup(selectedPhoto.id, e.target.value)}
                      className="rounded border border-black/[0.08] bg-zinc-50 px-2 py-0.5 text-[12px] text-[#18181B] focus:outline-none"
                    >
                      {groups.map((g) => (
                        <option key={g} value={g}>
                          {g}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-zinc-400">活动时间</span>
                    <span className="text-zinc-700">{selectedPhoto.eventDate || '未识别'}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-zinc-400">文件保存</span>
                    <span className="text-zinc-500">{selectedPhoto.fileSavedTime}</span>
                  </div>
                </div>

                <div className="flex items-center justify-between border-t border-black/[0.06] pt-3">
                  <span className="text-[12px] text-[#18181B]">公开分享时包含</span>
                  <button
                    onClick={() => onToggleShareScope(selectedPhoto.id)}
                    className="rounded-md border border-black/[0.08] px-2.5 py-1 text-[11px] font-medium text-zinc-700 hover:bg-zinc-50"
                  >
                    {selectedPhoto.shareScope === 'team_only' ? '仅共记内部可见' : '允许公开导出'}
                  </button>
                </div>

                <div className="flex items-center justify-between border-t border-black/[0.06] pt-3">
                  <span className="text-[13px] text-[#18181B]">这张一定要留</span>
                  <button
                    onClick={() => onToggleMustKeep(selectedPhoto.id)}
                    className={`relative h-6 w-11 rounded-full p-0.5 transition-colors ${
                      selectedPhoto.isMustKeep ? 'bg-[#18181B]' : 'bg-zinc-300'
                    }`}
                  >
                    <span
                      className={`block h-5 w-5 rounded-full bg-white shadow transition-transform ${
                        selectedPhoto.isMustKeep ? 'translate-x-5' : 'translate-x-0'
                      }`}
                    />
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

        {/* TAB 2: STORYLINES */}
        {activeTab === 'story' && (
          <div className="space-y-5">
            <div className="overflow-hidden rounded-xl border border-black/[0.08] bg-white divide-y divide-black/[0.06]">
              {project.storylines.map((sl) => {
                const active = sl.id === project.activeStorylineId;
                return (
                  <button
                    key={sl.id}
                    onClick={() => onSelectStoryline(sl.id)}
                    className="flex w-full items-center justify-between gap-3 px-4 py-3.5 text-left transition hover:bg-zinc-50"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="text-[14px] font-medium text-[#18181B]">
                        {sl.title}
                      </div>
                      <div className="mt-0.5 text-[12px] leading-snug text-zinc-500">
                        {sl.angleDesc}
                      </div>
                    </div>
                    {active && <Check className="h-4 w-4 shrink-0 text-[#18181B]" />}
                  </button>
                );
              })}
            </div>

            <div className="space-y-3">
              <div>
                <label className="mb-1 block text-[12px] text-zinc-500">记录意图</label>
                <input
                  type="text"
                  value={project.userIntent}
                  onChange={(e) => onUpdateIntent(e.target.value)}
                  className="w-full rounded-lg border border-black/[0.08] bg-white px-3 py-2 text-[13px] text-[#18181B] focus:border-[#18181B] focus:outline-none"
                />
              </div>

              <div>
                <label className="mb-1 block text-[12px] text-zinc-500">画面氛围</label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={moodDraft}
                    onChange={(e) => setMoodDraft(e.target.value)}
                    className="flex-1 rounded-lg border border-black/[0.08] bg-white px-3 py-2 text-[13px] text-[#18181B] focus:border-[#18181B] focus:outline-none"
                  />
                  <button
                    onClick={() => onUpdateMoodExpression(moodDraft)}
                    className="rounded-lg bg-[#18181B] px-3.5 py-2 text-[12px] font-medium text-white hover:bg-zinc-800"
                  >
                    应用
                  </button>
                </div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {(project.id === 'proj_rain'
                    ? ['安静的雨天', '冒雨赶路也很好笑']
                    : ['安静认真的手作下午', '手忙脚乱但超好笑的市集']
                  ).map((preset) => (
                    <button
                      key={preset}
                      onClick={() => {
                        setMoodDraft(preset);
                        onUpdateMoodExpression(preset);
                      }}
                      className="rounded-md border border-black/[0.08] bg-white px-2.5 py-1 text-[11px] text-zinc-600 hover:border-zinc-400 hover:text-[#18181B]"
                    >
                      {preset}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* TAB 3: EVIDENCE, DOUBT & REAL PYTORCH INFERENCE */}
        {activeTab === 'evidence' && (
          <div className="space-y-4">
            <button
              disabled={isInferring}
              onClick={async () => {
                setIsInferring(true);
                await onRunPyTorchInference();
                setIsInferring(false);
              }}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#18181B] px-4 py-2.5 text-[12px] font-medium text-white transition hover:bg-zinc-800 disabled:opacity-50"
            >
              <Cpu className="h-3.5 w-3.5" />
              {isInferring ? '梳理关联中...' : '重新梳理照片关联'}
            </button>

            {inferenceStatus && (
              <div className="rounded-lg border border-black/[0.08] bg-white px-3 py-2 text-[11px] text-zinc-600">
                {inferenceStatus}
              </div>
            )}

            {project.doubt && (
              <div className="overflow-hidden rounded-xl border border-black/[0.08] bg-white">
                <div className="p-4 text-[13px] leading-relaxed text-[#18181B]">
                  {project.doubt.question}
                </div>
                {project.doubt.status === 'pending' ? (
                  <div className="grid grid-cols-2 border-t border-black/[0.06] text-[12px]">
                    <button
                      onClick={() => onAnswerDoubt('confirmed_same')}
                      className="border-r border-black/[0.06] py-2.5 font-medium text-[#18181B] hover:bg-zinc-50"
                    >
                      是同一件作品
                    </button>
                    <button
                      onClick={() => onAnswerDoubt('confirmed_different')}
                      className="py-2.5 text-zinc-500 hover:bg-zinc-50 hover:text-[#18181B]"
                    >
                      不是同一件
                    </button>
                  </div>
                ) : (
                  <div className="border-t border-black/[0.06] px-4 py-2 text-[12px] text-zinc-500">
                    {project.doubt.status === 'confirmed_same'
                      ? '已确认同一件作品'
                      : '已解除关联'}
                  </div>
                )}
              </div>
            )}

            <div className="overflow-hidden rounded-xl border border-black/[0.08] bg-white divide-y divide-black/[0.06]">
              {project.evidences.map((ev) => {
                const pFrom = project.photos.find((p) => p.id === ev.fromPhotoId);
                const pTo = project.photos.find((p) => p.id === ev.toPhotoId);
                if (!pFrom || !pTo) return null;

                return (
                  <div key={ev.id} className="flex items-start gap-3 p-3.5">
                    <div className="flex shrink-0 -space-x-2 pt-0.5">
                      <img
                        src={pFrom.url}
                        alt={pFrom.title}
                        className="h-9 w-9 rounded object-cover ring-1 ring-white"
                      />
                      <img
                        src={pTo.url}
                        alt={pTo.title}
                        className="h-9 w-9 rounded object-cover ring-1 ring-white"
                      />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[12px] font-medium text-[#18181B]">
                          {ev.relationType}
                        </span>
                        <button
                          onClick={() => onRemoveEvidence(ev.id)}
                          className="shrink-0 text-[11px] text-zinc-400 hover:text-[#18181B]"
                        >
                          移除
                        </button>
                      </div>
                      <div className="mt-0.5 text-[11px] leading-snug text-zinc-500">
                        {ev.clueText}
                      </div>
                      {ev.modelAffinity !== undefined && (
                        <div className="mt-1.5 font-mono text-[10px] text-zinc-500">
                          亲和度 {ev.modelAffinity.toFixed(2)} · {ev.modelHeadClass}
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </aside>
  );
};
