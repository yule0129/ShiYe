import { RecordProject } from '../types/shiye';

interface StoredWorkspace {projects:RecordProject[];projectId:string}

function access(mode:IDBTransactionMode,value?:StoredWorkspace):Promise<StoredWorkspace|undefined> {
  return new Promise((resolve,reject)=>{
    const open=indexedDB.open('shiye-local-journals',1);
    open.onupgradeneeded=()=>open.result.createObjectStore('workspace');
    open.onerror=()=>reject(open.error);
    open.onsuccess=()=>{
      const db=open.result;
      const tx=db.transaction('workspace',mode);
      const store=tx.objectStore('workspace');
      const request=value ? store.put(value,'current') : store.get('current');
      tx.oncomplete=()=>{db.close();resolve(value?undefined:request.result);};
      tx.onabort=tx.onerror=()=>{db.close();reject(tx.error);};
    };
  });
}
export const readWorkspace=()=>access('readonly').then(value=>value?{...value,projects:value.projects.map(project=>({...project,stickers:project.stickers.filter(sticker=>sticker.id!=='stk_charm')}))}:value);
export const writeWorkspace=(value:StoredWorkspace)=>access('readwrite',value);
