import React, { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Plus, ChevronLeft, ChevronRight } from 'lucide-react';
import { RecordProject } from '../types/shiye';
import { TEAM_MEMBERS } from '../data/mock_activity';
import { DraggableAppleSheet } from './AppleMorphingPrimitives';

interface BookshelfViewProps {
  projects: RecordProject[];
  onSelectProject: (projectId: string) => void;
  onCreateNewProject: (title: string, isShared: boolean) => void;
}

export const BookshelfView: React.FC<BookshelfViewProps> = ({
  projects,
  onSelectProject,
  onCreateNewProject,
}) => {
  const [subMode, setSubMode] = useState<'gallery' | 'flipbook'>('gallery');
  const [spreadIndex, setSpreadIndex] = useState(0);
  const [showNewModal, setShowNewModal] = useState(false);
  const [newTitle, setNewTitle] = useState('周末的自由记录');
  const [newShared, setNewShared] = useState(true);

  const handleCreate = () => {
    if (!newTitle.trim()) return;
    onCreateNewProject(newTitle.trim(), newShared);
    setShowNewModal(false);
  };

  return (
    <div className="mx-auto max-w-5xl px-6 py-8 text-[#1C1C1E]">
      {/* Apple Native Header + Segmented Control */}
      <div className="mb-8 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-[28px] font-bold tracking-tight text-[#1C1C1E]">
            手账与生活记录
          </h2>
          <p className="mt-1 text-[13px] text-[#8E8E93]">
            选择一篇继续编辑，或以翻页手账本重温近期片段
          </p>
        </div>

        <div className="flex items-center gap-3">
          <div className="inline-grid grid-cols-2 rounded-[9px] bg-[#767680]/[0.12] p-[2px] text-[13px] font-medium">
            <button
              onClick={() => setSubMode('gallery')}
              className={`rounded-[7px] px-4 py-1 transition ${
                subMode === 'gallery'
                  ? 'bg-white text-[#1C1C1E] shadow-[0_1px_3px_rgba(0,0,0,0.12)]'
                  : 'text-[#3C3C43]/80 hover:text-[#1C1C1E]'
              }`}
            >
              全部记录
            </button>
            <button
              onClick={() => setSubMode('flipbook')}
              className={`rounded-[7px] px-4 py-1 transition ${
                subMode === 'flipbook'
                  ? 'bg-white text-[#1C1C1E] shadow-[0_1px_3px_rgba(0,0,0,0.12)]'
                  : 'text-[#3C3C43]/80 hover:text-[#1C1C1E]'
              }`}
            >
              翻页阅读
            </button>
          </div>

          <button
            onClick={() => setShowNewModal(true)}
            className="inline-flex items-center gap-1 rounded-full bg-[#18181B] px-4 py-1.5 text-[13px] font-medium text-white transition hover:bg-zinc-800"
          >
            <Plus className="h-4 w-4" />
            新建记录
          </button>
        </div>
      </div>

      {/* Mode 1: Clean Photo Album Grid */}
      {subMode === 'gallery' ? (
        <div className="grid grid-cols-1 gap-x-7 gap-y-10 md:grid-cols-3">
          {projects.map((proj) => {
            const activeStory =
              proj.storylines.find((s) => s.id === proj.activeStorylineId) ||
              proj.storylines[0];
            const coverPhoto = proj.photos[0];
            const memberNames = proj.members
              .map((mid) => TEAM_MEMBERS[mid].name)
              .join('、');

            return (
              <article
                key={proj.id}
                onClick={() => onSelectProject(proj.id)}
                className="group cursor-pointer"
              >
                <div className="aspect-[4/3] w-full overflow-hidden rounded-[12px] bg-stone-200 shadow-sm">
                  {(coverPhoto || activeStory?.savedPreview) && (
                    <img
                      src={activeStory?.savedPreview || coverPhoto?.url}
                      alt={proj.title}
                      className="h-full w-full object-cover transition duration-300 group-hover:scale-[1.03]"
                    />
                  )}
                </div>

                <div className="mt-3">
                  <div className="flex items-baseline justify-between text-[12px] text-[#8E8E93]">
                    <span>{proj.dateLabel}</span>
                    <span>{proj.isShared ? memberNames : '个人记录'}</span>
                  </div>
                  <h3 className="mt-0.5 text-[16px] font-semibold text-[#18181B] group-hover:underline group-hover:underline-offset-4">
                    {proj.title}
                  </h3>
                  <p className="mt-0.5 line-clamp-2 text-[13px] leading-snug text-[#8E8E93]">
                    {activeStory?.generatedSubtitle}
                  </p>
                </div>
              </article>
            );
          })}
        </div>
      ) : (
        /* Mode 2: Double-Page Flipbook Reader */
        <div className="rounded-[18px] bg-white p-6 shadow-sm ring-1 ring-black/[0.04]">
          <div className="mb-5 flex items-center justify-between text-[13px] text-[#8E8E93]">
            <span>按日期收录</span>
            <div className="flex items-center gap-3">
              <button
                disabled={spreadIndex === 0}
                onClick={() => setSpreadIndex((s) => Math.max(0, s - 1))}
                className="inline-flex items-center gap-1 text-[#C86D51] disabled:opacity-30"
              >
                <ChevronLeft className="h-4 w-4" />
                上一页
              </button>
              <span className="text-[12px] font-medium text-[#1C1C1E]">
                {spreadIndex + 1} / 2
              </span>
              <button
                disabled={spreadIndex >= 1}
                onClick={() => setSpreadIndex((s) => Math.min(1, s + 1))}
                className="inline-flex items-center gap-1 text-[#C86D51] disabled:opacity-30"
              >
                下一页
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>
          </div>

          <AnimatePresence mode="wait">
            <motion.div
              key={spreadIndex}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.25 }}
              className="grid grid-cols-1 gap-8 rounded-[14px] bg-[#F2F2F7] p-6 md:grid-cols-2"
            >
              {spreadIndex === 0 ? (
                <>
                  <div className="flex flex-col justify-between">
                    <div>
                      <h3 className="text-[20px] font-semibold text-[#1C1C1E]">
                        2026 秋 · 拾页手账本
                      </h3>
                      <div className="mt-5 overflow-hidden rounded-[12px] bg-white">
                        {projects.map((p, idx) => (
                          <React.Fragment key={p.id}>
                            {idx > 0 && <div className="ml-4 h-px bg-[#3C3C43]/[0.12]" />}
                            <button
                              onClick={() => onSelectProject(p.id)}
                              className="flex w-full items-center justify-between px-4 py-3 text-left transition active:bg-[#767680]/[0.08]"
                            >
                              <span className="text-[14px] font-medium text-[#1C1C1E]">
                                {p.title}
                              </span>
                              <span className="text-[12px] text-[#8E8E93]">{p.dateLabel}</span>
                            </button>
                          </React.Fragment>
                        ))}
                      </div>
                    </div>
                  </div>
                  <FlipPagePreview project={projects[0]} onOpen={() => onSelectProject(projects[0].id)} />
                </>
              ) : (
                <>
                  <FlipPagePreview project={projects[1]} onOpen={() => onSelectProject(projects[1].id)} />
                  <FlipPagePreview project={projects[2]} onOpen={() => onSelectProject(projects[2].id)} />
                </>
              )}
            </motion.div>
          </AnimatePresence>
        </div>
      )}

      {/* Apple Native Sheet Modal for New Record */}
      <AnimatePresence>
        {showNewModal && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.2 }}
            onClick={() => setShowNewModal(false)}
            className="fixed inset-0 z-50 flex items-end justify-center bg-black/30 p-0 backdrop-blur-sm sm:items-center sm:p-4"
          >
            <DraggableAppleSheet
              onClose={() => setShowNewModal(false)}
              className="w-full max-w-sm rounded-t-[26px] p-5 pt-3 sm:rounded-[22px]"
            >
              <h3 className="text-[17px] font-semibold text-[#1C1C1E]">新建记录</h3>
              <div className="mt-4 overflow-hidden rounded-[12px] bg-white">
                <div className="px-4 py-2.5">
                  <input
                    type="text"
                    value={newTitle}
                    onChange={(e) => setNewTitle(e.target.value)}
                    placeholder="记录名称"
                    className="w-full bg-transparent text-[14px] text-[#1C1C1E] focus:outline-none"
                  />
                </div>
                <div className="ml-4 h-px bg-[#3C3C43]/[0.12]" />
                <div className="grid grid-cols-2 p-1 text-[13px] font-medium">
                  <button
                    onClick={() => setNewShared(false)}
                    className={`rounded-[8px] py-1.5 ${
                      !newShared ? 'bg-[#F2F2F7] text-[#1C1C1E]' : 'text-[#8E8E93]'
                    }`}
                  >
                    个人记录
                  </button>
                  <button
                    onClick={() => setNewShared(true)}
                    className={`rounded-[8px] py-1.5 ${
                      newShared ? 'bg-[#F2F2F7] text-[#1C1C1E]' : 'text-[#8E8E93]'
                    }`}
                  >
                    多人共同记录
                  </button>
                </div>
              </div>
              <div className="mt-5 flex justify-end gap-3 text-[13px] font-medium">
                <button
                  onClick={() => setShowNewModal(false)}
                  className="apple-press px-3 py-1.5 text-[#8E8E93]"
                >
                  取消
                </button>
                <button
                  onClick={handleCreate}
                  className="apple-press rounded-full bg-[#18181B] px-4 py-1.5 text-white"
                >
                  创建
                </button>
              </div>
            </DraggableAppleSheet>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

const FlipPagePreview: React.FC<{
  project: RecordProject;
  onOpen: () => void;
}> = ({ project, onOpen }) => {
  const story =
    project.storylines.find((s) => s.id === project.activeStorylineId) ||
    project.storylines[0];
  const displayPhotos = project.photos.slice(0, 3);

  return (
    <div
      onClick={onOpen}
      className="group cursor-pointer rounded-[12px] bg-white p-5 shadow-sm transition hover:shadow-md"
    >
      <div className="text-[12px] text-[#8E8E93]">{project.dateLabel}</div>
      <h4 className="mt-1 text-[17px] font-semibold text-[#1C1917] group-hover:text-[#C86D51]">
        {story?.generatedTitle}
      </h4>
      <p className="mt-1 text-[13px] text-[#8E8E93]">{story?.generatedSubtitle}</p>

      {story?.savedPreview ? <img src={story.savedPreview} alt="保存的模型手账" className="mt-4 h-auto w-full rounded-lg" /> : <div className="mt-4 grid grid-cols-2 gap-2">
        {displayPhotos.map((p, i) => (
          <div
            key={p.id}
            className={`overflow-hidden rounded-[6px] bg-stone-200 ${
              i === 0 ? 'col-span-2 aspect-[16/9]' : 'aspect-[4/3]'
            }`}
          >
            <img src={p.url} alt={p.title} className="h-full w-full object-cover" />
          </div>
        ))}
      </div>}
    </div>
  );
};
