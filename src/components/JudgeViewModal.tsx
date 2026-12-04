import { useEffect, useState } from 'react';
import reportSchema from '../data/scorer_report.json';

interface LoadedModel {
  loaded: boolean;
  parameterCount: number;
  checkpoint: string;
  weightBytes: number;
  latestInference?: {inferenceMs: number; inputCount: number; scope: string};
}

interface Health {
  models: Record<string,LoadedModel>;
  paramCount: number;
  weightMB: number;
  device: string;
}

const number = (n: number, digits = 2) => n.toLocaleString('zh-CN', { maximumFractionDigits: digits });
const pct = (n: number) => `${number(n)}%`;
const table = 'w-full border-collapse text-left text-sm [&_th]:border-b [&_th]:border-[#d5cfc1] [&_th]:py-2 [&_td]:border-b [&_td]:border-[#e4ded0] [&_td]:py-2 [&_td]:pr-2';

export function JudgeViewModal({relations=[]}:{relations?:Array<{kind?:string;confidence:number;fromId:string;toId:string}>}) {
  const [live,setLive]=useState<{health:Health;report:typeof reportSchema}>();
  const [error,setError]=useState('');
  useEffect(() => {
    const abort=new AbortController();
    Promise.all(['/api/health','/api/model_reports'].map(async path=>{
      const response=await fetch(path,{signal:abort.signal});
      if (!response.ok) throw new Error('无法读取本地权重或训练报告。');
      return response.json();
    })).then(([health,report])=>{if (!abort.signal.aborted) setLive({health,report});})
      .catch(()=>{if (!abort.signal.aborted) setError('无法读取本地权重或训练报告。');});
    return ()=>abort.abort();
  },[]);
  if (!live) return <p role="status" className="text-sm text-stone-700">{error || '正在读取本机模型和实测报告…'}</p>;
  const {health,report}=live;
  const loaded=(name:string)=>health.models[name]?.loaded;
  const raw=report.event.rawHoldout;
  const diffused=report.event.diffusedHoldout;
  return <div className="grid gap-7 text-[#302c24]">
    {!!relations.length && <section aria-label="当前页关系证据"><h3 className="font-serif text-xl">当前页关系证据</h3><ul className="mt-2 space-y-1 text-sm">{relations.map((r,i)=><li key={i}>{({bts:'BTS',closeup:'PopOut',reverse:'Reverse180'} as Record<string,string>)[r.kind??'']??r.kind} · {r.fromId} → {r.toId} · 模型置信度 {pct(r.confidence*100)}</li>)}</ul></section>}
    <section aria-label="本地推理">
      <p className="mb-3 font-mono text-sm">{health.device.toUpperCase()} · {number(health.paramCount,0)} 参数 · {number(health.weightMB)} MB</p>
      <div className="overflow-x-auto"><table className={table}>
        <thead><tr><th>已加载权重</th><th>参数</th><th>单次本地计时</th></tr></thead>
        <tbody>{Object.entries(health.models).map(([key,model])=><tr key={key}>
          <td><strong>{key}</strong><small className="block text-stone-600">{model.checkpoint}</small></td>
          <td>{model.loaded ? number(model.parameterCount,0) : '未加载'}</td>
          <td title={model.latestInference?.scope}>{model.latestInference ? <>
            {number(model.latestInference.inferenceMs,3)} ms
            <small className="block text-stone-600">{model.latestInference.scope} · {model.latestInference.inputCount} 个输入</small>
          </>:'暂无实测'}</td>
        </tr>)}</tbody>
      </table></div>
    </section>
    {loaded('E2ECAEventNet') && <section>
      <h3 className="font-serif text-xl">跨视角关系</h3>
      <p className="mt-2 text-sm">关系准确率 {pct(raw.relAcc)} · 宏平均召回 {pct(raw.relMacroRecall)} · {raw.positiveCount} 对留测正样本</p>
      <table className={table}><thead><tr><th>检索口径</th><th>mAP</th><th>Recall@1</th><th>Recall@5</th></tr></thead>
        <tbody>{[['裸特征',raw],['图扩散＋重排',diffused]].map(([label,r])=>{
          const row=r as typeof raw;
          return <tr key={String(label)}><td>{String(label)}</td><td>{pct(row.mAP)}</td><td>{pct(row.recall1)}</td><td>{pct(row.recall5)}</td></tr>;
        })}</tbody>
      </table>
      <dl className="mt-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
        {raw.relationClasses.map((key,i)=><div key={key}><dt>{key}</dt><dd>{pct(raw.perClassRecall[i])}</dd></div>)}
      </dl>
      <p className="mt-3 text-xs text-stone-600">关系标签采用原清单的图像统计代理标签。</p>
    </section>}
    {loaded('PersonEdgeGAT') && <section>
      <h3 className="font-serif text-xl">人物区域关联</h3>
      <p className="mt-2 text-xs text-stone-600">{report.person.testSourcePhotos} 张留测原图，比较真实检测区域的遮挡代理对。</p>
      <table className={table}><thead><tr><th>设置</th><th>Precision</th><th>Recall</th><th>F1</th></tr></thead>
        <tbody>{report.person.ablation.map(row=><tr key={row.method}><td>{row.method}</td><td>{pct(row.precision)}</td><td>{pct(row.recall)}</td><td>{pct(row.f1)}</td></tr>)}</tbody>
      </table>
    </section>}
    {loaded('ScrapbookAestheticLayoutNet') && <section>
      <h3 className="font-serif text-xl">手账偏好模型</h3>
      <p className="mt-2 text-sm">{report.plog.visualSize.join('×')} 输入 · {report.plog.epochsRun} 轮 · {report.plog.critic_head.sampleCount} 个独立测试候选</p>
      <p className="mt-2 font-mono text-sm">Pearson {number(report.plog.critic_head.pearson,3)} · Spearman {number(report.plog.critic_head.spearman,3)} · 成对排序 {pct(report.plog.critic_head.pairAccuracy*100)}</p>
      <p className="mt-2 text-xs text-stone-600">合格候选内部 Pearson {number(report.plog.critic_head.safeCandidates.pearson,3)} · Spearman {number(report.plog.critic_head.safeCandidates.spearman,3)} · {report.plog.critic_head.safeCandidates.sampleCount} 张；整体指标包含明显缺陷负例。</p>
      {report.plog.certifiedGateLog && <p className="mt-2 text-xs text-stone-600">验证门控 {report.plog.certifiedGateLog.filter(g=>g.accepted).length} / {report.plog.certifiedGateLog.length} 次通过 · T_cal {number(report.plog.T_cal,3)}。{report.plog.modelPublication.incumbentRetained?'本轮候选均被拦截，保留原认证权重。':'使用验证集认证通过的候选权重。'}偏好相对分经过温度校准，独立于白盒设计分。</p>}
    </section>}
  </div>;
}
