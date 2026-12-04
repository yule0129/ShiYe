import type { FreehandStroke, RecordProject } from '../legacy/types/shiye';

export interface MergedWorkspace {
  projects: RecordProject[];
  activeProjectId: string;
  strokePages: Record<string, FreehandStroke[]>;
}

function access(mode: IDBTransactionMode, value?: MergedWorkspace): Promise<MergedWorkspace | undefined> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open('shiye-merged-workspace', 1);
    request.onupgradeneeded = () => request.result.createObjectStore('workspace');
    request.onerror = () => reject(request.error);
    request.onsuccess = () => {
      const database = request.result;
      const transaction = database.transaction('workspace', mode);
      const store = transaction.objectStore('workspace');
      const result = value ? store.put(value, 'current') : store.get('current');
      transaction.oncomplete = () => { database.close(); resolve(value ? undefined : result.result); };
      transaction.onabort = transaction.onerror = () => { database.close(); reject(transaction.error); };
    };
  });
}

export const readMergedWorkspace = () => access('readonly');
export const saveMergedWorkspace = (value: MergedWorkspace) => access('readwrite', value);
