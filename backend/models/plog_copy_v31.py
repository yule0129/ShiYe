"""Source-grounded journal copy and actual typographic density settings."""
import re
POLICIES={'airy':{'target':[.10,.12],'notes':5,'characters':37,'asides':4},'balanced':{'target':[.13,.16],'notes':6,'characters':49,'asides':5},'rich':{'target':[.17,.20],'notes':8,'characters':57,'asides':7}}
THOUGHTS=(
 '这张就按原样收着吧，没摆好的角度也很可爱。照片不用每张都完美，有自己的小脾气才好认。',
 '这一格归你，旁边那格归我。回头再看才发现，同一个地方从不同方向拍，原来会有这么多小细节。',
 '本来只是随手按了一下快门，现在反而很喜欢它。认真挑照片的时候，才舍不得把这些小瞬间划走。',
 '先别急着往下翻，我想给这张多留一点位置。不用讲什么大道理，自己看着顺眼就已经很值得存了。',
 '这张和旁边那张一定要放在一起。一个负责交代整件事，一个负责把小地方讲清楚，谁都别落单。',
 '有些画面看第一遍没注意，整理的时候才突然停住。原来最想留下来的，就是这种没打算特意记住的片刻。',
 '相册里绕了一圈，还是把它捞回来了。总觉得这一页少了它就不太像自己，所以这次不纠结了，留下。',
 '给这一格留一点歪歪扭扭的空间。想写什么就写什么，像聊天一样，把照片旁边没来得及说的话补上。',
 '拍完以后再看，每个人注意的东西都不一样。自己的那张要留，朋友递来的另一种看法也要留在旁边。',
 '刚刚差点把这一张略过去了。再停一秒，又觉得还是它最对味，不抢眼也没关系，我自己知道就行。',
)
ASIDES=('好会拍','我先收下','看细节','歪点可爱','这格喜欢','偏爱一下','别漏啦','再看一眼','是我的菜','这个绝了')

def natural_copy(photo,role,story,index,count):
 supplied=re.sub(r'\s+','',photo.caption).strip('。，！？')
 # Preserve user-supplied facts; the rest is explicitly subjective journal voice.
 name=story.get('name');own=story.get('member')==photo.member
 leads=('这一张我想单独留着','先给这个角度留个位置','这格有点舍不得删','从这边看也太喜欢了','小地方也值得认真留一张','翻到这里就想多停一会儿','这张先别滑过去','把这个瞬间放在页边')
 lead=supplied if supplied and index<len(THOUGHTS) and index<story.get('_photoCount',9) else leads[index%len(leads)]
 intent=story.get('userIntent','').strip()
 if index==0 and intent:lead=intent
 thought=THOUGHTS[index%len(THOUGHTS)]
 if name:lead=(('我拍的：','这一格我来：','我的角度：')[index%3] if own else ('朋友替我留的：','收到另一个角度：','这格多亏朋友：')[index%3])+lead
 value=lead+'。'+thought
 # Different lengths are editorial choices, not repeated padding sentences.
 clauses=re.findall(r'[^，。！？]+[，。！？]?',value);out=''
 for c in clauses:
  out+=c
  if len(out)>=count:break
 return (out or value).rstrip('，。！？')+'。'


def short_texts(photos,roles,title,story,style,palette,variant,block,safe_ink):
 story={**story,'_photoCount':len(photos)}
 policy=POLICIES.get(story.get('density'),POLICIES['balanced']);paper='#f7f0dc' if style=='kraft_torn' else palette['paper'];ink=safe_ink(palette['paperInk'],paper);overrides=story.get('copyOverrides',{})
 intent=story.get('userIntent','').strip()
 if intent:
  heading=re.split('[，。！？,!?]',intent)[0][:12];title=(story.get('name','')+'的'+heading[:10]) if story.get('name') else heading
 title=overrides.get('title') or title or '这一天有点喜欢'
 texts=[block(title,(24,12,668,0),44,'title',style,palette,'title',maximum=2)]
 # Every text block is real; metrics are computed from the selected font glyphs.
 notes=[];seen_ends=set();role_list=roles.get('roles',[])
 for j in range(policy['notes']):
  photo=photos[j%len(photos)];field=photo.id if j<len(photos) else f'journal_note_{j}'
  value=overrides.get(field) or natural_copy(photo,role_list[j%len(role_list)] if role_list else 'support',story,j,policy['characters'])
  ending=re.split('[。！？]',value.rstrip('。！？'))[-1]
  if ending in seen_ends and field not in overrides:value=natural_copy(photo,'support',story,j+len(photos),policy['characters'])
  seen_ends.add(re.split('[。！？]',value.rstrip('。！？'))[-1])
  notes.append(block(value,(0,0,150,0),15 if story.get('density')=='airy' or (len(photos)<=4 and story.get('density','balanced')=='balanced') else 14,'note',style,palette,field,maximum=30,padding=4))
 # Variable-height pockets chosen from the actual reference, not fixed page rows.
 from backend.models.plog_retrieval import caption_pockets_v31
 pockets=caption_pockets_v31(roles.get('_prototype'),[t['box'][3] for t in notes],style)
 for j,(t,(x,y)) in enumerate(zip(notes,pockets)):
  t['box']=(x,y,t['box'][2],t['box'][3]);t['rotation']=(-1 if (j+variant)%2 else 1)*(2.2+(j%3)*.9);texts.append(t)
 dates=[getattr(p,'event_date','') for p in photos];date=next((re.search(r'(\d{1,2})月(\d{1,2})日',s) for s in dates if re.search(r'(\d{1,2})月(\d{1,2})日',s)),None)
 stamp=f'{int(date[1]):02}.{int(date[2]):02} / our little moments' if date else 'here & now / our little moments'
 texts.append(block(overrides.get('journal_date') or stamp,(28,64,580,0),28,'date',style,palette,'journal_date',maximum=1))
 location=re.search(r'(北区草坪|校园草坪|草坪|书店|夜市|市集|咖啡馆|教室)',intent+' '+story.get('scene','')+' '+' '.join(p.caption for p in photos))
 vert_copy=overrides.get('journal_location') or (f'在{location[1]}慢慢走' if location else '把今天装进口袋')
 texts.append(block(vert_copy,(684,180,26,280),17,'vertical_aside',style,palette,'journal_location',vertical=True,maximum=10))
 for t in texts:t.update(bare=True,fill=paper,ink=ink)
 return texts
