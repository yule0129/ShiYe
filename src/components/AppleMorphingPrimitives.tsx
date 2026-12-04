import React, { useEffect, useRef, useState } from 'react';
import {
  AnimatePresence,
  motion,
  MotionValue,
  useDragControls,
  useMotionValue,
  useSpring,
  useTransform,
} from 'framer-motion';

/* ============================================================================
 * 1. MorphingPopover — Origin-Aware iOS / macOS Pull-Down Popover
 *    Keeps the trigger button rock-solid (never distorts text) and
 *    materializes a unified Liquid Glass card anchored to the trigger.
 * ============================================================================ */
interface MorphingPopoverProps {
  isOpen: boolean;
  onOpenChange: (open: boolean) => void;
  trigger: React.ReactNode;
  triggerClassName?: string;
  contentClassName?: string;
  align?: 'left' | 'center' | 'right';
  children: React.ReactNode;
}

export const MorphingPopover: React.FC<MorphingPopoverProps> = ({
  isOpen,
  onOpenChange,
  trigger,
  triggerClassName = '',
  contentClassName = '',
  align = 'left',
  children,
}) => {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!isOpen) return;
    const onDown = (e: PointerEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        onOpenChange(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onOpenChange(false);
    };
    document.addEventListener('pointerdown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('pointerdown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [isOpen, onOpenChange]);

  const origin =
    align === 'center' ? 'top center' : align === 'right' ? 'top right' : 'top left';
  const alignPos =
    align === 'center'
      ? 'left-1/2 -translate-x-1/2'
      : align === 'right'
      ? 'right-0'
      : 'left-0';

  return (
    <div ref={containerRef} className="relative inline-flex items-center">
      <button
        type="button"
        onClick={() => onOpenChange(!isOpen)}
        className={`apple-press ${triggerClassName}`}
      >
        {trigger}
      </button>

      <AnimatePresence>
        {isOpen && (
          <motion.div
            initial={{ opacity: 0, scale: 0.92, y: -4, filter: 'blur(6px)' }}
            animate={{ opacity: 1, scale: 1, y: 0, filter: 'blur(0px)' }}
            exit={{ opacity: 0, scale: 0.94, y: -4, filter: 'blur(4px)' }}
            transition={{ type: 'spring', bounce: 0.08, duration: 0.24 }}
            style={{ transformOrigin: origin }}
            className={`apple-popover absolute top-full z-50 mt-2 overflow-hidden ${alignPos} ${contentClassName}`}
          >
            {children}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

/* ============================================================================
 * 2. DynamicIslandPill — Single Persistent Container Morphing
 *    True iOS Dynamic Island physics: one container smoothly morphs its
 *    width, height, and radius without unmounting or stretching inner text.
 * ============================================================================ */
interface DynamicIslandPillProps {
  isExpanded: boolean;
  onExpandedChange: (open: boolean) => void;
  compactContent: React.ReactNode;
  expandedContent: React.ReactNode;
}

export const DynamicIslandPill: React.FC<DynamicIslandPillProps> = ({
  isExpanded,
  onExpandedChange,
  compactContent,
  expandedContent,
}) => {
  const islandRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!isExpanded) return;
    const onDown = (e: PointerEvent) => {
      if (islandRef.current && !islandRef.current.contains(e.target as Node)) {
        onExpandedChange(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onExpandedChange(false);
    };
    document.addEventListener('pointerdown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('pointerdown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [isExpanded, onExpandedChange]);

  return (
    <motion.div
      ref={islandRef}
      layout
      onClick={() => {
        if (!isExpanded) onExpandedChange(true);
      }}
      transition={{ type: 'spring', bounce: 0.14, duration: 0.38 }}
      style={{ borderRadius: isExpanded ? 24 : 9999 }}
      className={`overflow-hidden bg-[#1C1917] text-[#FAF8F5] shadow-[0_10px_28px_rgba(28,25,23,0.22)] ring-1 ring-white/10 ${
        isExpanded ? 'min-w-[290px] max-w-[380px] p-3.5' : 'cursor-pointer px-3.5 py-1.5'
      }`}
    >
      <AnimatePresence mode="wait" initial={false}>
        {!isExpanded ? (
          <motion.div
            key="compact"
            initial={{ opacity: 0, filter: 'blur(2px)' }}
            animate={{ opacity: 1, filter: 'blur(0px)' }}
            exit={{ opacity: 0, filter: 'blur(2px)' }}
            transition={{ duration: 0.14 }}
          >
            {compactContent}
          </motion.div>
        ) : (
          <motion.div
            key="expanded"
            initial={{ opacity: 0, filter: 'blur(3px)' }}
            animate={{ opacity: 1, filter: 'blur(0px)' }}
            exit={{ opacity: 0, filter: 'blur(2px)' }}
            transition={{ duration: 0.18 }}
          >
            {expandedContent}
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  );
};

/* ============================================================================
 * 3. ExpandableGlassDock (from toolbar-expandable.tsx + dock.tsx)
 *    A single unified floating Liquid Glass vessel:
 *    - Upper chamber smoothly resizes height & crossfades when activePanel is set
 *    - Bottom bar uses continuous per-pixel useMotionValue Gaussian magnification
 * ============================================================================ */
export interface DockToolItem {
  id: string;
  label: string;
  icon: React.ReactNode;
  active?: boolean;
  isPrimaryPlus?: boolean;
  onClick: () => void;
  panel?: React.ReactNode;
}

interface ExpandableGlassDockProps {
  items: DockToolItem[];
  activePanelId: string | null;
  onClosePanel: () => void;
}

const DockIconButton: React.FC<{
  item: DockToolItem;
  mouseX: MotionValue<number>;
  isPanelOpen: boolean;
}> = ({ item, mouseX, isPanelOpen }) => {
  const ref = useRef<HTMLButtonElement>(null);
  const [hovered, setHovered] = useState(false);

  const mouseDistance = useTransform(mouseX, (val) => {
    const rect = ref.current?.getBoundingClientRect();
    if (!rect) return 999;
    return val - rect.left - rect.width / 2;
  });

  const sizeTransform = useTransform(mouseDistance, distance => 36 + 14 * Math.exp(-(distance * distance) / (2 * 48 * 48)));
  const size = useSpring(sizeTransform, { mass: 0.12, stiffness: 220, damping: 16 });
  const iconScale = useTransform(size, [36, 50], [1, 1.24]);

  return (
    <div className="relative flex flex-col items-center justify-end">
      <AnimatePresence>
        {hovered && !isPanelOpen && (
          <motion.span
            initial={{ opacity: 0, y: 4, scale: 0.9 }}
            animate={{ opacity: 1, y: -4, scale: 1 }}
            exit={{ opacity: 0, y: 2, scale: 0.92 }}
            transition={{ duration: 0.12, ease: [0.23, 1, 0.32, 1] }}
            className="apple-popover pointer-events-none absolute -top-8 whitespace-nowrap rounded-full px-2.5 py-0.5 text-[11px] font-medium text-[#1C1917]"
          >
            {item.label}
          </motion.span>
        )}
      </AnimatePresence>

      <motion.button
        ref={ref}
        type="button"
        aria-label={item.label}
        onPointerEnter={() => setHovered(true)}
        onPointerLeave={() => setHovered(false)}
        onClick={item.onClick}
        style={{ width: size, height: size }}
        className={`apple-press relative flex items-center justify-center rounded-full transition-colors ${
          item.isPrimaryPlus
            ? item.active
              ? 'bg-[#C86D51] text-white'
              : 'bg-[#1C1917] text-[#FAF8F5]'
            : item.active
            ? 'bg-[#1C1917] text-[#FAF8F5]'
            : 'text-[#1C1917]/80 hover:bg-black/[0.06]'
        }`}
      >
        <motion.span
          style={{ scale: iconScale }}
          animate={item.isPrimaryPlus ? { rotate: item.active ? 45 : 0 } : undefined}
          transition={{ type: 'spring', stiffness: 420, damping: 24 }}
          className="inline-flex items-center justify-center"
        >
          {item.icon}
        </motion.span>
        {item.active && !item.isPrimaryPlus && (
          <span className="absolute -bottom-0.5 h-1 w-1 rounded-full bg-[#C86D51]" />
        )}
      </motion.button>
    </div>
  );
};

export const ExpandableGlassDock: React.FC<ExpandableGlassDockProps> = ({
  items,
  activePanelId,
  onClosePanel,
}) => {
  const mouseX = useMotionValue(Infinity);
  const containerRef = useRef<HTMLDivElement>(null);
  const contentRef = useRef<HTMLDivElement>(null);
  const [contentHeight, setContentHeight] = useState(0);

  const activeItem = items.find((it) => it.id === activePanelId && it.panel);

  useEffect(() => {
    if (!contentRef.current) {
      setContentHeight(0);
      return;
    }
    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        setContentHeight(entry.contentRect.height);
      }
    });
    ro.observe(contentRef.current);
    return () => ro.disconnect();
  }, [activePanelId]);

  useEffect(() => {
    if (!activePanelId) return;
    const onDown = (e: PointerEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        onClosePanel();
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClosePanel();
    };
    document.addEventListener('pointerdown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('pointerdown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [activePanelId, onClosePanel]);

  return (
    <div ref={containerRef} className="apple-glass-dock fixed bottom-5 left-1/2 z-30 -translate-x-1/2">
      <motion.div
        layout
        transition={{ type: 'spring', bounce: 0.12, duration: 0.34 }}
        className="apple-popover flex flex-col items-center rounded-[26px]"
      >
        {/* Expandable Upper Chamber inside the SAME Liquid Glass body */}
        <AnimatePresence initial={false}>
          {activeItem && (
            <motion.div
              key="dock-chamber"
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: contentHeight || 'auto', opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ type: 'spring', bounce: 0.08, duration: 0.32 }}
              className="w-[330px] sm:w-[390px]"
            >
              <div ref={contentRef} className="border-b border-black/[0.06] p-3.5">
                <AnimatePresence mode="wait">
                  <motion.div
                    key={activeItem.id}
                    initial={{ opacity: 0, filter: 'blur(3px)', y: 4 }}
                    animate={{ opacity: 1, filter: 'blur(0px)', y: 0 }}
                    exit={{ opacity: 0, filter: 'blur(2px)', y: -4 }}
                    transition={{ duration: 0.18, ease: [0.23, 1, 0.32, 1] }}
                  >
                    {activeItem.panel}
                  </motion.div>
                </AnimatePresence>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Continuous Gaussian Magnification Bottom Dock Row */}
        <div
          onPointerMove={(e) => mouseX.set(e.clientX)}
          onPointerLeave={() => mouseX.set(Infinity)}
          className="flex h-12 items-end gap-1.5 px-2.5 pb-1.5"
        >
          {items.map((item, idx) => (
            <React.Fragment key={item.id}>
              {idx === 1 && (
                <div className="mx-0.5 mb-2.5 h-4 w-px bg-black/[0.08]" aria-hidden />
              )}
              <DockIconButton
                item={item}
                mouseX={mouseX}
                isPanelOpen={Boolean(activeItem)}
              />
            </React.Fragment>
          ))}
        </div>
      </motion.div>
    </div>
  );
};

/* ============================================================================
 * 4. DraggableAppleSheet — Grabber-Only Drag-to-Dismiss Sheet
 *    Uses useDragControls() so ONLY the top grabber bar initiates vertical
 *    drag-to-dismiss; inner canvases and turntables never fight the sheet.
 * ============================================================================ */
interface DraggableAppleSheetProps {
  children: React.ReactNode;
  onClose: () => void;
  className?: string;
}

export const DraggableAppleSheet: React.FC<DraggableAppleSheetProps> = ({
  children,
  onClose,
  className = '',
}) => {
  const dragControls = useDragControls();

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.96, y: 40, filter: 'blur(4px)' }}
      animate={{ opacity: 1, scale: 1, y: 0, filter: 'blur(0px)' }}
      exit={{ opacity: 0, scale: 0.96, y: 40, filter: 'blur(2px)' }}
      transition={{ type: 'spring', bounce: 0.06, duration: 0.34 }}
      drag="y"
      dragListener={false}
      dragControls={dragControls}
      dragConstraints={{ top: 0, bottom: 0 }}
      dragElastic={{ top: 0.04, bottom: 0.5 }}
      onDragEnd={(_, info) => {
        if (info.offset.y > 85 || info.velocity.y > 360) {
          onClose();
        }
      }}
      onClick={(e) => e.stopPropagation()}
      style={{ transformOrigin: 'center bottom' }}
      className={`apple-popover ${className}`}
    >
      <div
        onPointerDown={(e) => dragControls.start(e)}
        className="flex w-full cursor-grab touch-none justify-center pb-3 pt-1 active:cursor-grabbing"
        aria-hidden
      >
        <div className="h-[5px] w-9 rounded-full bg-[#1C1917]/20" />
      </div>
      {children}
    </motion.div>
  );
};
