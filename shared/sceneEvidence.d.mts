export interface SceneObservation {id:string;label:string;confidence:number|null;source:string;faces?:number;support?:number}
export interface ScenePhoto {top:{label:string;probability:number}[];observations:SceneObservation[];ms:number}
export function topScenePredictions(logits:Float32Array,labels:string[]):ScenePhoto['top'];
export function sceneObservations(top:ScenePhoto['top'],faces:number,cues:{upperBlue:number;green:number;brightness:number},catalog:Record<string,{classes:string[];label:string}>):SceneObservation[];
export function albumObservations(photos:ScenePhoto[]):SceneObservation[];
