import React, { useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { X, Download, Shield, BookOpen, CheckCircle2 } from 'lucide-react';
import { RecordProject, StorylineOption } from '../types/shiye';
import { DraggableAppleSheet } from './AppleMorphingPrimitives';

interface PrivacyExportModalProps {
  renderPage: (options: { onlyPublicPhotos: boolean; hideMemberNotes: boolean }) => Promise<string>;
  isOpen: boolean;
  project: RecordProject;
  storyline: StorylineOption;
  onClose: () => void;
  onSaveToBookshelf: () => Promise<void>;
  onPublishVersion: () => void;
}

export const PrivacyExportModal: React.FC<PrivacyExportModalProps> = ({
  isOpen,
  renderPage,
  project,
  storyline,
  onClose,
  onSaveToBookshelf,
  onPublishVersion,
}) => {
  const [exporting, setExporting] = useState(false);
  const [hideMemberNotes, setHideMemberNotes] = useState(false);
  const [onlyPublicPhotos, setOnlyPublicPhotos] = useState(true);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  const exportablePhotos = storyline.selectedPhotoIds
    .map((id) => project.photos.find((p) => p.id === id))
    .filter((p) => Boolean(p) && (!onlyPublicPhotos || p?.shareScope !== 'team_only'));

  const handleDownloadPng = async () => {
    setExporting(true);
    setSavedNotice(null);
    try {
      const url = await renderPage({ onlyPublicPhotos, hideMemberNotes });
      const link = document.createElement('a');
      link.href = url;
      link.download = `${project.title}-PLOG.png`;
      link.click();
      setSavedNotice('已导出高清手账（含贴纸与手绘）');
    } catch (error) {
      setSavedNotice(error instanceof Error ? error.message : '导出失败，请重试');
    } finally { setExporting(false); }
  };

  return (
    <AnimatePresence>
      {isOpen && (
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
            className="w-full max-w-lg rounded-t-[26px] p-6 pt-3 sm:rounded-[24px]"
          >
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h3 className="text-base font-semibold text-[#18181B]">保存、协作确认与分享预览</h3>
            <p className="text-xs text-zinc-500">
              {project.isShared
                ? `当前版本：${project.versionLabel}（保留队友已确认内容，不直接覆盖）`
                : '收入个人翻页手账本，或导出单页 PLOG 图片'}
            </p>
          </div>
          <button onClick={onClose} className="rounded-full p-1.5 text-zinc-400 hover:bg-zinc-100">
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Collaborative Version History */}
        {project.isShared && (
          <div className="mb-4 rounded-xl border border-black/[0.06] bg-[#F7F7F5] p-3.5 text-xs">
            <div className="mb-2 flex items-center justify-between">
              <span className="font-medium text-[#18181B]">协作版本保护</span>
              <button
                onClick={() => {
                  onPublishVersion();
                  setSavedNotice('已提交协作确认并发布最新成品版本');
                }}
                className="rounded-md bg-[#18181B] px-2.5 py-1 text-[11px] font-medium text-white hover:bg-zinc-800"
              >
                确认发布成品
              </button>
            </div>
            <div className="space-y-1 text-[11px] text-zinc-500">
              <div>v1 · 小夏上传摊位全景并创建共同记录</div>
              <div>v2 · 语乐锁定合照并补充手作过程备注（受保护）</div>
              <div className="text-[#18181B]">当前 · 你的修改将作为新版本合并，不覆盖他人锁定项</div>
            </div>
          </div>
        )}

        <div className="divide-y divide-black/[0.06] overflow-hidden rounded-[16px] bg-[#F4F1EA]/75">
          <div className="flex items-center justify-between px-4 py-3.5">
            <div className="flex items-center gap-2.5">
              <Shield className="h-4 w-4 text-[#78716C]" />
              <div>
                <div className="text-xs font-medium text-[#1C1917]">分享时移除成员私人备注</div>
                <div className="text-[11px] text-[#78716C]">仅保留公开标题与配图短句</div>
              </div>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={hideMemberNotes}
              onClick={() => setHideMemberNotes((v) => !v)}
              className={`relative inline-flex h-[28px] w-[46px] shrink-0 cursor-pointer items-center rounded-full p-[2px] transition-colors duration-200 ${
                hideMemberNotes ? 'bg-[#C86D51]' : 'bg-black/[0.14]'
              }`}
            >
              <motion.span
                layout
                transition={{ type: 'spring', stiffness: 520, damping: 32 }}
                className={`block h-[24px] w-[24px] rounded-full bg-white shadow-[0_2px_6px_rgba(0,0,0,0.22)] ${
                  hideMemberNotes ? 'translate-x-[18px]' : 'translate-x-0'
                }`}
              />
            </button>
          </div>

          <div className="flex items-center justify-between px-4 py-3.5">
            <div>
              <div className="text-xs font-medium text-[#1C1917]">
                仅导出允许公开的照片 ({exportablePhotos.length}/{storyline.selectedPhotoIds.length})
              </div>
              <div className="text-[11px] text-[#78716C]">自动过滤上传者设为“仅共记内部可见”的照片</div>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={onlyPublicPhotos}
              onClick={() => setOnlyPublicPhotos((v) => !v)}
              className={`relative inline-flex h-[28px] w-[46px] shrink-0 cursor-pointer items-center rounded-full p-[2px] transition-colors duration-200 ${
                onlyPublicPhotos ? 'bg-[#C86D51]' : 'bg-black/[0.14]'
              }`}
            >
              <motion.span
                layout
                transition={{ type: 'spring', stiffness: 520, damping: 32 }}
                className={`block h-[24px] w-[24px] rounded-full bg-white shadow-[0_2px_6px_rgba(0,0,0,0.22)] ${
                  onlyPublicPhotos ? 'translate-x-[18px]' : 'translate-x-0'
                }`}
              />
            </button>
          </div>
        </div>

        {savedNotice && (
          <div className="mt-3 flex items-center gap-1.5 rounded-xl bg-zinc-100 px-3 py-2 text-xs font-medium text-[#18181B]">
            <CheckCircle2 className="h-4 w-4" />
            {savedNotice}
          </div>
        )}

        <div className="mt-5 flex flex-col gap-2 sm:flex-row">
          <button
            disabled={exporting}
            onClick={async () => {
              setExporting(true);
              try { await onSaveToBookshelf(); }
              catch (error) { setSavedNotice(error instanceof Error ? error.message : '保存失败，请重试'); }
              finally { setExporting(false); }
            }}
            className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-full border border-black/[0.12] bg-white px-4 py-2 text-xs font-medium text-[#18181B] hover:bg-zinc-50"
          >
            <BookOpen className="h-4 w-4" />
            保存到手账本
          </button>
          <button
            onClick={() => void handleDownloadPng()}
            disabled={exporting}
            className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-full bg-[#18181B] px-4 py-2 text-xs font-medium text-white hover:bg-zinc-800"
          >
            <Download className="h-4 w-4" />
            导出单页 PLOG 图片
          </button>
        </div>
      </DraggableAppleSheet>
    </motion.div>
      )}
    </AnimatePresence>
  );
};
