"""Short, role-grounded journal captions, with one canonical text layer list."""
import re
from backend.models.plog_page_geometry import annotation

POCKETS={
 'denim_cloud':[(535,115,160),(535,260,160),(24,805,162),(260,840,190),(535,795,160)],
 'kraft_torn':[(540,95,150),(22,620,150),(24,825,160),(280,840,160),(540,805,150)],
 'editorial_magazine':[(22,120,150),(22,270,150),(22,420,150),(22,745,150),(300,855,178)],
 'film_polaroid':[(24,95,160),(535,95,160),(24,840,160),(270,840,160),(535,835,160)],
 'dopamine_collage':[(20,110,145),(550,125,145),(20,815,160),(280,835,165),(550,815,145)],
}
TAILS=('这份开心要留着。','下次还想一起再来。','这一页先替我收好。','朋友的镜头真懂我。','翻回来还会笑的吧。')
FALLBACKS=('把没准备好的笑，也留在朋友的镜头里。','这一张终于拍到了，正在帮大家找角度的你。','小小的细节也想收藏，留给下次翻看的自己。','大家看见的角度不同，拼起来就是我们的今天。','照片先收好，哪天翻到这里，再一起笑一次。')

def compact(value,index,preserve_prefix=False):
    value=re.sub(r'\s+','',value).strip('。，、！？：；')
    clauses=[p for p in re.split(r'[。！？]',value) if p]
    joined=(clauses[0]+'，'+clauses[1].split('，')[0]) if preserve_prefix and len(clauses)>1 and len(clauses[0])<12 else ''
    value=joined if 12<=len(joined)<=27 else next((p for p in clauses if 12<=len(p)<=27),clauses[0] if clauses else FALLBACKS[index%5])
    value=value[:27].rstrip('，、：；')+'。'
    if len(value)<24:
        tails=(*TAILS,'记住啦。','先收藏。','留着慢慢翻。','今天也值得纪念。','以后翻到这里还想一起笑。')
        tails=tails[index%len(tails):]+tails[:index%len(tails)]
        value=next((value+tail for tail in tails if 24<=len(value+tail)<=28),value)
    if len(value)<12:value=FALLBACKS[index%5]
    return value[:28]

def short_texts(photos,roles,title,story,style,palette,variant,block,safe_ink):
    paper='#f7f0dc' if style=='kraft_torn' else palette['paper'];ink=safe_ink(palette['paperInk'],paper)
    title_size={'denim_cloud':44,'kraft_torn':40,'editorial_magazine':44,'film_polaroid':40,'dopamine_collage':42}[style]
    texts=[block(title or '把今天装进口袋',(28,17,640,0),title_size,'title',style,palette,'title',maximum=1)]
    pockets=POCKETS[style][:4 if len(photos)>=9 else 5]
    if style=='kraft_torn' and len(photos)<=6:
        pockets=[pockets[0],(22,110,150),*pockets[2:]]
    if roles.get('_prototype'):
        from backend.models.plog_retrieval import caption_pockets
        adapted=caption_pockets(roles['_prototype'],len(pockets))
        if len(adapted)==len(pockets):pockets=adapted
    seen=set();seen_starts=set();role_list=roles.get('roles',[])
    for j,(x,y,w) in enumerate(pockets):
        photo=photos[j%len(photos)];field=photo.id if j<len(photos) else f'journal_note_{j}'
        lead,_=annotation(photo,{'index':j%len(photos),'role':role_list[j%len(photos)] if role_list else 'hero' if j%len(photos)==roles.get('hero') else 'detail' if j%len(photos)==roles.get('detail') else 'support'},story)
        override=story.get('copyOverrides',{}).get(field)
        value=compact(override if isinstance(override,str) and override.strip() else lead,j,preserve_prefix=bool(story.get('member')) and not isinstance(override,str))
        if value in seen or value[:12] in seen_starts:value=compact(FALLBACKS[(j+variant)%5],j)
        if value in seen:value=compact(FALLBACKS[(j+variant+1)%5],j)
        seen.add(value);seen_starts.add(value[:12])
        texts.append(block(value,(x,y,w,0),18,'note',style,palette,field,maximum=5))
    if len(photos)<8:
        texts.append(block('把今天装进口袋',(696,435,20,125),15,'tag',style,palette,vertical=True))
    texts.append(block('MEMORIES / 01 · 大家一起，慢慢收藏',(31,77,272,0),13,'date',style,palette,maximum=1))
    for t in texts:t.update(bare=True,fill=paper,ink=ink,fontFamily='serif' if style=='editorial_magazine' else 'handwriting')
    unique=[];seen_text=set()
    for t in texts:
        value=re.sub(r'\s+','',t['text'])
        if value not in seen_text:unique.append(t);seen_text.add(value)
    return unique
