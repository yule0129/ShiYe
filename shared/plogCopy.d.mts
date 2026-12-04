import type {SceneObservation} from './sceneEvidence.mjs';
export const CLICHES:string[];
export const FRONTAL:string[];
export function clicheHits(text:string):string[];
export interface StructuredCopy {displayTitle:string;lead:{long:string;short:string};body:string;photoCaptions:string[];metaTags:string[];metaStrip:string;pageLabel:string;dateLabel:string;timeSpan:string;rejectedClauses:string[];explicitEntities:string[];clicheBlacklistHits:number;roboticBlacklistHits:number;textStatistics:{totalCharacters:number;leadLongCharacters:number;leadShortCharacters:number;metaStripCharacters:number}}
export function structuredCopy(data?:{intent?:string;photoCount?:number;evidence?:{totalFaces?:number;warmth?:number;sceneConcepts?:SceneObservation[]};dateLabel?:string;timeSpan?:string;pageIndex?:number;pageCount?:number}):StructuredCopy;

export function metadataLines(text:string,columns?:number,measure?:(value:string)=>number):string[];
