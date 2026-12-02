#!/usr/bin/env python3
# 西西直播(原豆包) py v2.2 (2026-12-02 看日志升版): 数据源改为 /schedule 页 __NUXT_DATA__ 当天全量(含未进精选接口的场次)
# NUXT是扁平payload数组: 字段值=整数索引引用, 递归解引用(int->arr[int], 仅容器继续). 信号: 比赛页payload相邻[名,m3u8]对
# 兜底: 页面抓取失败回退 /api/v1/schedules/public/local 精选. name: 未开始 主队 VS 客队 / 已开始 主队 0:0 客队
import re, json, time, requests
from base.spider import Spider as BaseSpider

HOST = 'https://www.xixizb.com'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36'

class Spider(BaseSpider):
    LIVE_ST = {'live', 'lv', 'l', '1st', '2nd', 'ht', 'in', 'ing', 'playing'}
    FIN_ST = {'ft', 'fin', 'finished', 'end', 'post', 'aet', 'pen', 'cancel', 'canc', 'postponed', 'abandoned', 'walkover', 'delayed', 'nt', 'susp'}

    def getName(self):
        return "西西直播"

    def init(self, extend=""):
        self.host = HOST
        self.ua = UA
        self._cache = {}
        self._CACHE_TTL = 300

    def _get_cache(self, key):
        e = self._cache.get(key)
        if e and time.time() - e['t'] < self._CACHE_TTL:
            return e['v']
        return None

    def _set_cache(self, key, val):
        self._cache[key] = {'v': val, 't': time.time()}

    def _headers(self):
        return {
            'User-Agent': self.ua,
            'Referer': self.host + '/',
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8'
        }

    def _get(self, url, timeout=12, referer=None):
        try:
            h = self._headers()
            if referer:
                h['Referer'] = referer
            r = requests.get(url, headers=h, timeout=timeout)
            return r.text if r.status_code == 200 else ''
        except:
            return ''

    def _get_json(self, url, timeout=12):
        try:
            t = self._get(url, timeout)
            return json.loads(t or '{}')
        except:
            return {}

    def _nuxt_pool(self, html):
        if not html:
            return None
        m = re.search(r'id="__NUXT_DATA__"[^>]*>([\s\S]*?)</script>', html)
        if not m:
            return None
        try:
            arr = json.loads(m.group(1).replace('\\/', '/'))
            return arr if isinstance(arr, list) else None
        except:
            return None

    def _nuxt_resolve(self, pool, v, depth=0):
        if depth > 15 or pool is None:
            return v
        if isinstance(v, dict):
            return {k: self._nuxt_resolve(pool, x, depth + 1) for k, x in v.items()}
        if isinstance(v, list):
            return [self._nuxt_resolve(pool, x, depth + 1) for x in v]
        if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < len(pool):
            r = pool[v]
            if isinstance(r, (dict, list)):
                return self._nuxt_resolve(pool, r, depth + 1)
            return r
        return v

    def _clean(self, s):
        return re.sub(r'<[^>]+>', '', str(s or '')).replace('&nbsp;', ' ').replace('&amp;', '&').strip()

    def _fmt_time(self, iso_str):
        if not iso_str:
            return ''
        try:
            t_str = re.sub(r'(\.\d+)?Z$', '', str(iso_str))
            from datetime import datetime, timezone, timedelta
            dt = datetime.strptime(t_str, '%Y-%m-%dT%H:%M:%S').replace(tzinfo=timezone.utc)
            local = dt.astimezone(timezone(timedelta(hours=8)))
            return local.strftime('%m-%d %H:%M')
        except:
            return ''

    def _norm_pool_match(self, pool, x):
        d = self._nuxt_resolve(pool, x)
        ht, at = d.get('home') or {}, d.get('away') or {}
        ht = ht if isinstance(ht, dict) else {}
        at = at if isinstance(at, dict) else {}
        sc = d.get('score')
        hs = as_ = None
        if isinstance(sc, dict):
            hs, as_ = sc.get('homeScore'), sc.get('awayScore')
        if hs is None:
            hs = d.get('homeScore')
        if as_ is None:
            as_ = d.get('awayScore')
        mid = d.get('id')
        if not mid:
            return None
        return {
            'id': mid,
            'league': self._clean(d.get('league') or ''),
            'home': self._clean(ht.get('name') or ''),
            'away': self._clean(at.get('name') or ''),
            'homeLogo': ht.get('logoPath') or ht.get('logo') or '',
            'awayLogo': at.get('logoPath') or at.get('logo') or '',
            'matchTime': d.get('startsAt') or d.get('matchTime') or '',
            'status': str(d.get('status') or '').lower(),
            'hs': hs,
            'as': as_,
            'isImportant': bool(d.get('isImportant')),
        }

    def _fetch_nuxt(self):
        pool = self._nuxt_pool(self._get(HOST + '/schedule', referer=HOST + '/'))
        if not pool:
            return []
        items = []
        for x in pool:
            if isinstance(x, dict) and 'home' in x and 'away' in x and 'id' in x:
                it = self._norm_pool_match(pool, x)
                if it:
                    items.append(it)
        return items

    def _fetch_local(self):
        d = self._get_json(HOST + '/api/v1/schedules/public/local')
        data = (d or {}).get('data') or []
        if not isinstance(data, list):
            data = []
        items = []
        for x in data:
            mid = x.get('matchId')
            if not mid:
                continue
            items.append({
                'id': mid,
                'league': self._clean(x.get('league') or ''),
                'home': self._clean(x.get('teamA') or ''),
                'away': self._clean(x.get('teamB') or ''),
                'homeLogo': x.get('teamAImage') or '',
                'awayLogo': x.get('teamBImage') or '',
                'matchTime': x.get('matchTime') or '',
                'status': str(x.get('status') or '').lower(),
                'hs': '',
                'as': '',
                'isImportant': bool(x.get('isImportant')),
            })
        return items

    def _get_all_items(self):
        cached = self._get_cache('all_items')
        if cached is not None:
            return cached
        items = self._fetch_nuxt()
        if not items:
            items = self._fetch_local()
        self._set_cache('all_items', items)
        return items

    def _is_started(self, m):
        st = m.get('status', '')
        if st in self.LIVE_ST or st in self.FIN_ST:
            return True
        return bool(m.get('hs') not in (None, '') or m.get('as') not in (None, ''))

    def _is_live(self, m):
        return m.get('status', '') in self.LIVE_ST

    def _match_name(self, m):
        h, a = m.get('home', ''), m.get('away', '')
        if self._is_started(m):
            hs = m.get('hs')
            as_ = m.get('as')
            hs = 0 if hs in (None, '') else hs
            as_ = 0 if as_ in (None, '') else as_
            return f'{h} {hs}:{as_} {a}'
        return f'{h} VS {a}'

    def _remarks(self, m):
        parts = []
        if self._is_live(m):
            parts.append('\U0001f534')
        elif self._is_started(m):
            parts.append('\u2713')
        if m.get('isImportant'):
            parts.append('\u2b50')
        t = self._fmt_time(m.get('matchTime'))
        if t:
            parts.append(t)
        if m.get('league'):
            parts.append(m['league'])
        return ' '.join(parts) or '直播'

    def _build_item(self, m):
        return {
            'vod_id': f'live_{m["id"]}',
            'vod_name': self._match_name(m),
            'vod_pic': m.get('homeLogo') or m.get('awayLogo') or f'{HOST}/logo.png',
            'vod_remarks': self._remarks(m),
        }

    def _filter_tid(self, m, tid):
        if not tid or tid == 'all':
            return True
        if tid == 'live':
            return self._is_live(m)
        if tid == 'upcoming':
            return not self._is_started(m)
        if tid == 'important':
            return bool(m.get('isImportant'))
        return True

    def _get_classes(self):
        return [
            {'type_id': 'all', 'type_name': '全部'},
            {'type_id': 'live', 'type_name': '\U0001f534直播中'},
            {'type_id': 'upcoming', 'type_name': '待开赛'},
            {'type_id': 'important', 'type_name': '\u2b50重要'},
        ]

    def _parse_nuxt_signals(self, html):
        pool = self._nuxt_pool(html)
        if not pool:
            return []
        sigs = []
        for i, item in enumerate(pool):
            if isinstance(item, str) and re.search(r'\.(m3u8|flv|mp4)(\?|$)', item, re.I):
                name = pool[i - 1] if i > 0 and isinstance(pool[i - 1], str) and 0 < len(pool[i - 1]) < 24 else ('线路' + str(len(sigs) + 1))
                sigs.append((self._clean(name), item))
        return sigs

    def _match_signals(self, match_id):
        key = 'sigs_' + str(match_id)
        cached = self._get_cache(key)
        if cached is not None:
            return cached
        html = self._get(HOST + '/matches/' + str(match_id), referer=HOST + '/')
        sigs = self._parse_nuxt_signals(html)
        self._set_cache(key, sigs)
        return sigs

    def _match_detail(self, match_id):
        key = 'det_' + str(match_id)
        cached = self._get_cache(key)
        if cached is not None:
            return cached
        d = self._get_json(HOST + '/api/v1/matches/' + str(match_id))
        data = d if isinstance(d, dict) and 'home' in d else {}
        self._set_cache(key, data)
        return data

    def homeContent(self, filter):
        return {'class': self._get_classes(), 'filters': {}, 'list': self._get_recommend_list()}

    def _get_recommend_list(self):
        items = self._get_all_items()
        lv = [m for m in items if self._is_live(m)]
        up = [m for m in items if not self._is_started(m)]
        return [self._build_item(m) for m in (lv + up)[:30]]

    def categoryContent(self, tid, pg, filter, extend):
        try:
            tid = (extend or {}).get('cateId') or tid or 'all'
            pg = int(pg or 1)
            list_items = []
            for m in self._get_all_items():
                if not self._filter_tid(m, tid):
                    continue
                list_items.append(self._build_item(m))
            return {
                'page': pg, 'pagecount': 1, 'limit': len(list_items),
                'total': len(list_items), 'list': list_items
            }
        except:
            return {'page': 1, 'pagecount': 1, 'limit': 30, 'total': 0, 'list': []}

    def detailContent(self, ids):
        try:
            vid = (ids[0] if isinstance(ids, list) else str(ids or '')).strip()
            if not vid.startswith('live_'):
                return {'list': []}
            mid = vid[5:]
            m = None
            for mm in self._get_all_items():
                if str(mm['id']) == str(mid):
                    m = mm
                    break
            name = '比赛'
            if m:
                name = self._match_name(m)
            else:
                det = self._match_detail(mid)
                if det:
                    h, a = (det.get('home') or {}).get('name', ''), (det.get('away') or {}).get('name', '')
                    hs, as_ = det.get('homeScore'), det.get('awayScore')
                    if h and a:
                        score = f' {hs}:{as_} ' if hs is not None and as_ is not None else ' VS '
                        name = f'{h}{score}{a}'
            sigs = self._match_signals(mid)
            if not sigs:
                return {'list': [{
                    'vod_id': vid, 'vod_name': name,
                    'vod_pic': f'{HOST}/logo.png', 'vod_remarks': '暂无信号',
                    'vod_play_from': '西西直播', 'vod_play_url': '暂无${' + HOST + '/}',
                    'vod_content': '暂无可用信号(未开赛或无线路)'
                }]}
            play_urls = '#'.join(f'{n or ("线路" + str(i + 1))}${u}' for i, (n, u) in enumerate(sigs))
            return {'list': [{
                'vod_id': vid, 'vod_name': name,
                'vod_pic': f'{HOST}/logo.png',
                'vod_remarks': f'{len(sigs)}个信号',
                'vod_play_from': '西西直播', 'vod_play_url': play_urls,
                'vod_content': name
            }]}
        except:
            return {'list': []}

    def searchContent(self, kw, quick, pg):
        kw = str(kw or '').strip()
        list_items = []
        if kw:
            for m in self._get_all_items():
                hay = f"{m.get('home', '')}{m.get('away', '')}{m.get('league', '')}"
                if kw in hay:
                    list_items.append(self._build_item(m))
        return {'page': 1, 'pagecount': 1, 'limit': len(list_items), 'total': len(list_items), 'list': list_items}

    def playerContent(self, flag, id, vipFlags):
        try:
            url = str(id or '')
            if re.search(r'\.(m3u8|flv|mp4)(\?|$)', url, re.I):
                return {'parse': 0, 'url': url, 'header': {
                    'User-Agent': self.ua, 'Referer': HOST + '/', 'Origin': HOST
                }}
            return {'parse': 0, 'url': '', 'header': {'User-Agent': self.ua, 'Referer': HOST + '/'}}
        except:
            return {'parse': 0, 'url': str(id or '')}

    def localProxy(self, param):
        return [200, "text/plain", b"", {}]