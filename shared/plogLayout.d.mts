export interface Box {x:number;y:number;w:number;h:number}
export interface Pocket extends Box {angle:number;target:number;columns:number;carrierMode?:string}
export interface Plan {photos:Box[];captions:Pocket[];title:Box}
export const PAGE:{width:number;height:number};
export const TYPE_SCALE:Record<string,number>;
export const DESIGN_BUDGET:Record<string,number>;
export const THEMES:Record<string,{paper:string;ink:string;accent:string;highlight:string;font:string;title:string;diary:boolean}>;
export const FONT_NAMES:string[];
export function blueprint(theme:string,count:number,variation?:{mirror?:boolean}):Plan;
export function pocket(x:number,y:number,w:number,h:number):Box;
export function sentenceSegments(text:string,pockets?:Pocket[]):string[];
export function handwritingLines(text:string,width?:number):string[];
export function smartAperture(photo:{faces?:number[][];width:number;height:number},slot:Box,border:number,footer:number):{w:number;h:number;position:string};

export const PALETTES:Record<string,string[]>;
export function themeTokens(theme:string,variant?:number):typeof THEMES[string];
export function variationSignature(theme:string,carrier:string,mirror?:boolean,paletteVariant?:number):string;

export function directorCopy(intent?:string):{title:string;diary:string};
export function balancedPages<T>(items:T[]):T[][];
export function readExifCaptureTime(buffer:ArrayBuffer):string|undefined;
