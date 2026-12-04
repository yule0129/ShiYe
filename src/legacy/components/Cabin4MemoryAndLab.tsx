import React, { useRef, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { ArrowRight, ChevronDown, SlidersHorizontal } from 'lucide-react';
import { RecordProject } from '../types/shiye';
import { BookshelfView } from './BookshelfView';

interface Cabin4MemoryAndLabProps {
  projects: RecordProject[];
  onSelectProject: (projectId: string) => void;
  onCreateNewProject: (title: string, isShared: boolean) => void;
}

export const Cabin4MemoryAndLab: React.FC<Cabin4MemoryAndLabProps> = ({
  projects,
  onSelectProject,
  onCreateNewProject,
}) => {
  const [showCompareCard, setShowCompareCard] = useState(false);
  const [compareMode, setCompareMode] = useState<'split' | 'slider'>('split');
  const [sliderPos, setSliderPos] = useState(50);
  const sliderRef = useRef<HTMLDivElement>(null);

  const updateSliderFromPointer = (clientX: number) => {
    const rect = sliderRef.current?.getBoundingClientRect();
    if (!rect) return;
    const pct = Math.max(8, Math.min(92, ((clientX - rect.left) / rect.width) * 100));
    setSliderPos(pct);
  };

  return (
    <div className="mx-auto max-w-[1200px] space-y-10 px-6 py-8">
      {/* Apple Photos "Memories" Echo Banner + Expandable Before/After Comparison */}
      <section className="overflow-hidden rounded-[22px] bg-white shadow-[0_1px_3px_rgba(0,0,0,0.05),0_14px_40px_rgba(0,0,0,0.05)]">
        <div
          onClick={() => setShowCompareCard((v) => !v)}
          className="flex cursor-pointer flex-wrap items-center justify-between gap-4 px-6 py-5 transition-colors hover:bg-black/[0.015]"
        >
          <div className="flex items-center gap-4">
            {/* Overlapping Dual-Thumbnail Preview */}
            <div className="relative h-12 w-16 shrink-0">
              <img
                src="/photos/painting_detail.jpg"
                alt="十月调色"
                className="absolute left-0 top-0.5 h-11 w-11 -rotate-6 rounded-[10px] object-cover shadow-sm ring-2 ring-white"
              />
              <img
                src="/photos/half_finished.jpg"
                alt="市集半成品"
                className="absolute right-0 top-0.5 h-11 w-11 rotate-6 rounded-[10px] object-cover shadow-md ring-2 ring-white"
              />
            </div>

            <div>
              <div className="flex items-center gap-2">
                <h2 className="font-serif text-lg font-semibold tracking-tight text-[#1C1917]">
                  时光回响
                </h2>
                <span className="rounded-full bg-[#F4F1EA] px-2.5 py-0.5 text-[11px] font-medium text-[#78716C]">
                  时隔 26 天
                </span>
              </div>
              <p className="mt-0.5 text-[13px] text-[#78716C]">
                10月28日随手试的莫兰迪调色，变成了11月23日手作市集里送给室友的挂件礼物。
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                setShowCompareCard((v) => !v);
              }}
              className="apple-press inline-flex items-center gap-1.5 rounded-full bg-[#1C1917] px-4 py-1.5 text-xs font-medium text-[#FAF8F5] hover:bg-[#292524]"
            >
              <span>{showCompareCard ? '收起对比' : '今昔对比'}</span>
              <ChevronDown
                className={`h-3.5 w-3.5 transition-transform duration-300 ${
                  showCompareCard ? 'rotate-180' : ''
                }`}
              />
            </button>
          </div>
        </div>

        <AnimatePresence initial={false}>
          {showCompareCard && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: 'auto', opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ type: 'spring', bounce: 0.04, duration: 0.36 }}
              className="overflow-hidden border-t border-black/[0.06]"
            >
              <div className="p-6">
                <div className="mb-4 flex items-center justify-between">
                  <span className="text-xs font-medium text-[#78716C]">
                    点击卡片可跳转对应手账 · 或切换滑动对比
                  </span>
                  <button
                    type="button"
                    onClick={() => setCompareMode((m) => (m === 'split' ? 'slider' : 'split'))}
                    className="apple-press inline-flex items-center gap-1.5 rounded-full bg-black/[0.05] px-3 py-1 text-[11px] font-medium text-[#1C1917] hover:bg-black/[0.09]"
                  >
                    <SlidersHorizontal className="h-3 w-3" />
                    {compareMode === 'split' ? '滑动对比' : '并排查看'}
                  </button>
                </div>

                {compareMode === 'split' ? (
                  /* Tight 2-Column Split Comparison with Floating Seam Badge */
                  <div className="relative grid grid-cols-1 gap-4 md:grid-cols-2">
                    <div
                      onClick={() => onSelectProject('proj_oct')}
                      className="group relative cursor-pointer overflow-hidden rounded-[16px] bg-stone-100"
                    >
                      <img
                        src="/photos/painting_detail.jpg"
                        alt="十月调色练习"
                        className="h-56 w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                      />
                      <div className="pointer-events-none absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/70 via-black/20 to-transparent p-4 text-white">
                        <div className="text-[11px] text-white/80">10月28日 · 十月日常</div>
                        <div className="mt-0.5 text-sm font-semibold">社团室水彩调色</div>
                      </div>
                    </div>

                    <div
                      onClick={() => onSelectProject('proj_market')}
                      className="group relative cursor-pointer overflow-hidden rounded-[16px] bg-stone-100"
                    >
                      <img
                        src="/photos/half_finished.jpg"
                        alt="市集半成品"
                        className="h-56 w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                      />
                      <div className="pointer-events-none absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/70 via-black/20 to-transparent p-4 text-white">
                        <div className="text-[11px] text-white/80">11月23日 · 手作市集</div>
                        <div className="mt-0.5 text-sm font-semibold">市集上色半成品</div>
                      </div>
                    </div>

                    {/* Floating Liquid Glass Seam Pill */}
                    <div className="apple-glass-pill pointer-events-none absolute left-1/2 top-1/2 hidden -translate-x-1/2 -translate-y-1/2 items-center gap-1.5 rounded-full px-3 py-1.5 text-[11px] font-semibold text-[#1C1917] md:inline-flex">
                      <span>26 天后</span>
                      <ArrowRight className="h-3 w-3 text-[#C86D51]" />
                    </div>
                  </div>
                ) : (
                  /* Interactive Before/After Clip-Path Drag Slider */
                  <div
                    ref={sliderRef}
                    onPointerDown={(e) => {
                      e.currentTarget.setPointerCapture(e.pointerId);
                      updateSliderFromPointer(e.clientX);
                    }}
                    onPointerMove={(e) => {
                      if (e.buttons === 1) updateSliderFromPointer(e.clientX);
                    }}
                    className="relative h-64 w-full cursor-ew-resize select-none overflow-hidden rounded-[16px] bg-stone-100 touch-none"
                  >
                    <img
                      src="/photos/half_finished.jpg"
                      alt="11月23日 · 市集上色半成品"
                      className="pointer-events-none h-full w-full object-cover"
                    />
                    <img
                      src="/photos/painting_detail.jpg"
                      alt="10月28日 · 社团室水彩调色"
                      style={{ clipPath: `inset(0 ${100 - sliderPos}% 0 0)` }}
                      className="pointer-events-none absolute inset-0 h-full w-full object-cover"
                    />
                    <div
                      style={{ left: `${sliderPos}%` }}
                      className="pointer-events-none absolute inset-y-0 w-0.5 -translate-x-1/2 bg-white shadow"
                    >
                      <div className="apple-glass-pill absolute left-1/2 top-1/2 flex h-8 w-8 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full text-[11px] font-bold text-[#1C1917]">
                        ↔
                      </div>
                    </div>
                    <span className="apple-glass-pill pointer-events-none absolute left-3 top-3 rounded-full px-2.5 py-0.5 text-[11px] font-medium text-[#1C1917]">
                      10月28日 · 调色
                    </span>
                    <span className="apple-glass-pill pointer-events-none absolute right-3 top-3 rounded-full px-2.5 py-0.5 text-[11px] font-medium text-[#1C1917]">
                      11月23日 · 成品
                    </span>
                  </div>
                )}
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </section>

      {/* Bookshelf & Double-Page Flipbook */}
      <BookshelfView
        projects={projects}
        onSelectProject={onSelectProject}
        onCreateNewProject={onCreateNewProject}
      />
    </div>
  );
};
