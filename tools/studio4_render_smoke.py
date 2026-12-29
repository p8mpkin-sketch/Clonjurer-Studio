"""Offline renderer test for both native Python and the Linux installer."""
import tempfile
from pathlib import Path

from core.browser_pool import SyncBrowserPool
from core.studio4 import author, media, publishing, spatial
from core.studio4.catalog import PALETTES


def main():
    pool=SyncBrowserPool.instance(1)
    try:
        for k in ('audio','document','slides','model','webgl','video'):
            with tempfile.TemporaryDirectory() as d:
                folder=Path(d)/'delivery'
                folder.mkdir()
                cover=Path(d)/'preview.png'
                doc=author.parse(dict(
                    title='巡游博物馆',summary='入口向左，沿蓝线到第一展厅。',colors=PALETTES['ocean'],
                    speech='你好，欢迎来到巡游博物馆。',seconds=4,language='zh',
                    pages=[dict(heading=s,lead='博物馆周末参观',points=['集合','参观','清点人数']) for s in ('集合','路线','收队')],
                    frames=[dict(heading=s,lead='自然博物馆',shape=s) for s in ('日出','花瓣','波浪')],
                    parts=[dict(shape=s,size=[1,1,1],at=[i-2,0,0],rotate=[0,0,0],color='#8855aa',orbit=.2)
                           for i,s in enumerate(['cone','cylinder','box','torus','sphere'])]),
                    dict(type=k,colors=[]))
                if k=='audio':
                    res=media.audio(doc,folder,cover)
                elif k=='video':
                    res=media.video(doc,folder,cover,pool,lambda *_:None)
                elif k in ('slides','document'):
                    res=publishing.render(doc,folder,k,pool,cover)
                else:
                    res=spatial.render(doc,folder,k=='webgl',pool,cover)
                assert cover.stat().st_size > 200
                print(k,res,flush=True)
    finally:
        pool._teardown_thread_browser()


if __name__=='__main__':
    main()
