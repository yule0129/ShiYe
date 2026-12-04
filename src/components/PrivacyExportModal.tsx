import React, { useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { X, Download, Shield, BookOpen, CheckCircle2 } from 'lucide-react';
import { RecordProject, StorylineOption } from '../types/shiye';
import { DraggableAppleSheet } from './AppleMorphingPrimitives';

interface PrivacyExportModalProps {
  isOpen: boolean;
  project: RecordProject;
  storyline: StorylineOption;
  onClose: () => void;
  onSaveToBookshelf: () => void;
  onPublishVersion: () => void;
}

export const PrivacyExportModal: React.FC<PrivacyExportModalProps> = ({
  isOpen,
  project,
  storyline,
  onClose,
  onSaveToBookshelf,
  onPublishVersion,
}) => {
  const [hideMemberNotes, setHideMemberNotes] = useState(false);
  const [onlyPublicPhotos, setOnlyPublicPhotos] = useState(true);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  const exportablePhotos = storyline.selectedPhotoIds
    .map((id) => project.photos.find((p) => p.id === id))
    .filter((p) => Boolean(p) && (!onlyPublicPhotos || p?.shareScope !== 'team_only'));

  const handleDownloadPng = () => {
    const canvas = document.createElement('canvas');
    canvas.width = 760;
    canvas.height = 980;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.fillStyle = '#FFFFFF';
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    ctx.fillStyle = '#71717A';
    ctx.font = '14px sans-serif';
    ctx.fillText(`${project.dateLabel} · 拾页共记`, 48, 52);

    ctx.fillStyle = '#18181B';
    ctx.font = 'bold 28px sans-serif';
    ctx.fillText(storyline.generatedTitle, 48, 92);

    ctx.fillStyle = '#52525B';
    ctx.font = '15px sans-serif';
    ctx.fillText(storyline.generatedSubtitle.slice(0, 42), 48, 122);

    exportablePhotos.slice(0, 4).forEach((p, idx) => {
      if (!p) return;
      const y = 160 + idx * 190;
      ctx.fillStyle = '#F7F7F5';
      ctx.beginPath();
      ctx.roundRect(48, y, 664, 165, 12);
      ctx.fill();

      ctx.fillStyle = '#18181B';
      ctx.font = 'bold 16px sans-serif';
      ctx.fillText(p.title, 72, y + 42);

      ctx.fillStyle = '#52525B';
      ctx.font = '14px sans-serif';
      const cap = storyline.photoCaptions[p.id] || '';
      ctx.fillText(cap.slice(0, 46), 72, y + 76);

      if (!hideMemberNotes && p.memberNote) {
        ctx.fillStyle = '#A1A1AA';
        ctx.font = '12px sans-serif';
        ctx.fillText(`备注：${p.memberNote}`, 72, y + 112);
      }
    });

    const a = document.createElement('a');
    a.href = canvas.toDataURL('image/png');
    a.download = `${project.title}-PLOG.png`;
    a.click();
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
            onClick={() => {
              setSavedNotice('已保存至翻页手账本');
              setTimeout(() => {
                setSavedNotice(null);
                onSaveToBookshelf();
              }, 600);
            }}
            className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-full border border-black/[0.12] bg-white px-4 py-2 text-xs font-medium text-[#18181B] hover:bg-zinc-50"
          >
            <BookOpen className="h-4 w-4" />
            保存到手账本
          </button>
          <button
            onClick={handleDownloadPng}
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
