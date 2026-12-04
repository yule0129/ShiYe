import type {Box} from './plogLayout.mjs';
export type DepthMode='auto'|'on'|'off';
export interface DepthMatte {alpha:Uint8ClampedArray;fraction:number;top:number;solidity:number}
export interface DepthCapPlan {edge:number;rise:number;top:number;destWidth:number;destHeight:number;scaleWidth:number;scaleHeight:number;offsetX:number;offsetY:number}
export interface DepthReport {enabled:boolean;mode:DepthMode;reason?:string;sourceIndex?:number;foregroundFraction?:number;protrusionPx?:number;overlapPixels:number;model?:string;bounds?:Box}
export function depthMode(value:unknown):DepthMode;
export function depthMatte(probability:Float32Array,width:number,height:number):DepthMatte|null;
export function depthCapPlan(mask:Pick<DepthMatte,'top'>,destWidth:number,destHeight:number,scaleWidth:number,scaleHeight:number,offsetX?:number,offsetY?:number):DepthCapPlan|null;
export function capBounds(matrix:DOMMatrix,width:number,edge:number,margin?:number):Box;
export function capTexture(image:CanvasImageSource,alpha:CanvasImageSource,plan:DepthCapPlan):HTMLCanvasElement;
