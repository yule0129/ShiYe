export type MemberId = 'user_a' | 'user_b' | 'user_c';

export type PhotoRole = 'hero' | 'context' | 'process' | 'detail' | 'finale';

export type LayoutOrganization =
  | 'process_flow'
  | 'multi_view'
  | 'before_after'
  | 'route_map'
  | 'collection_grid';

export type RelationType =
  | '同一活动'
  | '同一地点'
  | '疑似同一物件'
  | '过程变化'
  | '不同视角'
  | '主题呼应';

export interface TeamMember {
  id: MemberId;
  name: string;
  shortLabel: string;
  avatarColor: string;
}

export interface BoundingBox {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface PhotoItem {
  capturedAt?: string;
  id: string;
  url: string;
  title: string;
  aspect: 'landscape' | 'portrait' | 'square';
  uploaderId: MemberId;
  memberNote?: string;
  groupName: string; // e.g. '到达现场', '挑选材料', '一起制作', '完成合照'
  eventDate?: string; // e.g. '11月23日 (海报识别)'
  fileSavedTime: string; // e.g. '11月26日 21:40 (微信保存)'
  aiSummary: string; // What AI understood: scene, objects, text
  selectionReason: string; // Why selected & which clues it references
  role: PhotoRole;
  isLocked?: boolean;
  isMustKeep?: boolean;
  isPrivate?: boolean;
  shareScope?: 'public' | 'team_only';
  faceBoxes?: BoundingBox[];
  safeBlankPoint?: { x: number; y: number };
  similarCandidateIds?: string[];
  redundantFoldedCount?: number;
  stickerUrl?: string;
  stickerLabel?: string;
}

export interface EvidenceLink {
  id: string;
  fromPhotoId: string;
  toPhotoId: string;
  relationType: RelationType;
  clueText: string;
  confirmed: boolean;
  modelAffinity?: number;
  modelHeadClass?: string;
  attentionPeak?: number;
}

export interface DoubtQuestion {
  id: string;
  question: string;
  photoAId: string;
  photoBId: string;
  status: 'pending' | 'confirmed_same' | 'confirmed_different' | 'skipped';
}

export interface CanvasDoodle {
  id: string;
  type: 'curved_arrow' | 'brush_icon' | 'stamp_done' | 'rain_drop' | 'sparkle' | 'custom_figure';
  label: string;
  x: number; // % 0..100
  y: number;
  rotation: number;
  color: string;
}

export interface CanvasSticker {
  id: string;
  sourcePhotoId: string;
  label: string;
  imageUrl: string;
  x: number; // % 0..100
  y: number;
  scale: number;
  rotation: number;
  hasBorder: boolean;
  isLocked?: boolean;
}

export interface StorylineOption {
  savedPreview?: string;
  modelSettings?: {
    theme: string;
    locked: boolean;
    carrier: 'bare' | 'sticky_note' | 'receipt';
    depth: 'auto' | 'on' | 'off';
    intent: string;
    variation: number;
    page: number;
  };
  id: string;
  title: string;
  tag: string;
  recommended?: boolean;
  angleDesc: string;
  layoutOrg: LayoutOrganization;
  layoutLabel: string;
  moodTone: string;
  moodColor: string;
  selectedPhotoIds: string[];
  roleOverrides: Record<string, PhotoRole>;
  generatedTitle: string;
  generatedSubtitle: string;
  photoCaptions: Record<string, string>;
  doodles: CanvasDoodle[];
}

export interface RecordProject {
  id: string;
  title: string;
  dateLabel: string;
  isShared: boolean;
  members: MemberId[];
  userIntent: string;
  moodExpression: string;
  photos: PhotoItem[];
  evidences: EvidenceLink[];
  doubt?: DoubtQuestion;
  storylines: StorylineOption[];
  activeStorylineId: string;
  stickers: CanvasSticker[];
  versionLabel: string;
  protectedByMember?: string;
}

export interface FreehandStroke {
  id: string;
  color: string;
  width: number;
  points: Array<{ x: number; y: number }>;
}

export interface ScorerTrainingReport {
  modelName: string;
  parameterCount: number;
  epochsRun: number;
  trainingTimeSec: number;
  curves: Array<{
    epoch: number;
    trainLoss: number;
    valLoss: number;
    valF1: number;
    valRelAcc: number;
  }>;
  ablationTable: Array<{
    method: string;
    sameEventF1: number;
    hard180Recall: number;
    relationAcc: number;
    faceOcclusionRate: number;
  }>;
  attentionMatrix?: number[][];
  attentionTokenLabels?: string[];
  layoutEnergyCurve?: Array<{
    step: number;
    x: number;
    y: number;
    energy: number;
  }>;
  personAblationTable?: Array<{
    method: string;
    overallRecall: number;
    occludedBackRecall: number;
    passerbyFalsePositive: number;
  }>;
  personPropagationTraces?: Array<{
    boxId: string;
    photoId: string;
    uploader: string;
    faceConf: number;
    predicted: string;
    clothingSim: number;
    reason: string;
  }>;
  objectAblationTable?: Array<{
    method: string;
    precision: number;
    recall: number;
    f1: number;
  }>;
  objectChainTraces?: Array<{
    pair: string;
    stateTransition: string;
    simObj: number;
    simWorkspace: number;
    simHandOwner: number;
    totalScore: number;
  }>;
}
