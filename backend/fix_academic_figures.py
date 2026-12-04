"""Regenerate defense figures from saved measurements."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=Path.home()/'Desktop'/'拾页-答辩PPT真实算法实验包')
    args=parser.parse_args()
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams['font.sans-serif']=['Heiti TC','PingFang SC','Microsoft YaHei']
    args.output.mkdir(parents=True,exist_ok=True)
    event=json.loads((ROOT/'results/e2e_training_report.json').read_text())
    album=json.loads((ROOT/'results/album_models_training_report.json').read_text())
    fig,axes=plt.subplots(1,2,figsize=(10.5,4.2))
    axes[0].plot([r['epoch'] for r in event['history']],[r['valRelAcc'] for r in event['history']],color='#4d6e8d')
    axes[0].set(xlabel='Epoch',ylabel='验证关系准确率 (%)',title='关系分类续训')
    keys=['mAP','recall1','recall5']
    for index,name in enumerate(('rawHoldout','diffusedHoldout')):
        axes[1].bar([i+index*.32 for i in range(len(keys))],[event[name][key] for key in keys],width=.32,label=name)
    axes[1].set_xticks([i+.16 for i in range(len(keys))],keys)
    axes[1].set(ylabel='测试分数 (%)',ylim=(0,105),title='裸特征检索与扩散后检索')
    axes[1].legend()
    fig.tight_layout()
    fig.savefig(args.output/'Fig6_跨视角关系与双口径检索.png',dpi=300)
    plt.close(fig)
    for i,key,metric,label in [
        (7,'person_edge_gat','f1','遮挡代理对 F1 (%)'),
    ]:
        data=album[key]
        fig,axes=plt.subplots(1,2,figsize=(11,4.2))
        axes[0].plot(range(1,len(data['loss'])+1),data['loss'],color='#4d6e8d')
        axes[0].set(xlabel='Epoch',ylabel='训练损失')
        values=[row[metric] for row in data['ablation']]
        rows=axes[1].barh([row['method'] for row in data['ablation']],values,color='#6c8664')
        axes[1].bar_label(rows,fmt='%.1f%%',padding=3)
        axes[1].set(xlabel=label,xlim=(0,108))
        fig.tight_layout()
        fig.savefig(args.output/f'Fig{i}_{key}_训练与实测消融.png',dpi=300)
        plt.close(fig)


if __name__=='__main__':
    main()
