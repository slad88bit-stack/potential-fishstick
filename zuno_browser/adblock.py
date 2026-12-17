"""Zuno Browser — базовый блокировщик рекламы и трекеров по списку доменов."""
from __future__ import annotations

from typing import Any

from PyQt6.QtWebEngineCore import QWebEngineUrlRequestInfo, QWebEngineUrlRequestInterceptor

BLOCKED_DOMAINS: frozenset[str] = frozenset(
    """
doubleclick.net googlesyndication.com googleadservices.com google-analytics.com googletagmanager.com
googletagservices.com adservice.google.com pagead2.googlesyndication.com
adnxs.com adsrvr.org advertising.com adform.net rubiconproject.com pubmatic.com openx.net
criteo.com criteo.net taboola.com outbrain.com revcontent.com mgid.com zedo.com
casalemedia.com contextweb.com lijit.com sovrn.com 33across.com sharethrough.com smaato.net
amazon-adsystem.com media.net bidswitch.net indexww.com yieldmo.com teads.tv
scorecardresearch.com quantserve.com quantcast.com chartbeat.com chartbeat.net
hotjar.com hotjar.io mouseflow.com crazyegg.com fullstory.com luckyorange.com inspectlet.com
facebook.net connect.facebook.net pixel.facebook.com analytics.twitter.com ads-twitter.com
ads.linkedin.com px.ads.linkedin.com analytics.tiktok.com ads.tiktok.com
bat.bing.com clarity.ms adsymptotic.com bluekai.com demdex.net krxd.net exelator.com
mathtag.com turn.com rlcdn.com tapad.com agkn.com eyeota.net adition.com
mc.yandex.ru an.yandex.ru yandexadexchange.net adfox.ru adriver.ru
top-fwz1.mail.ru top.mail.ru counter.yadro.ru mediametrics.ru
segment.io segment.com mixpanel.com amplitude.com heap.io optimizely.com
newrelic.com nr-data.net branch.io appsflyer.com adjust.com kochava.com
popads.net popcash.net propellerads.com exoclick.com juicyads.com trafficjunky.net
adcolony.com applovin.com unity3ds.com vungle.com inmobi.com
moatads.com adsafeprotected.com doubleverify.com serving-sys.com
""".split()
)

BLOCKED_PATH_PARTS: tuple[str, ...] = (
    "/pagead/",
    "/adserver/",
    "/ads/banner",
    "/doubleclick/",
    "/googleads.",
    "/adsbygoogle",
    "/analytics.js",
    "/gtag/js",
    "/fbevents.js",
)


class AdBlocker(QWebEngineUrlRequestInterceptor):
    """Перехватчик запросов. Основные документы (навигация) никогда не блокируются."""

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self.enabled = True
        self.blocked = 0
        self._cache: dict[str, bool] = {}

    def _domain_blocked(self, host: str) -> bool:
        cached = self._cache.get(host)
        if cached is not None:
            return cached
        parts = host.split(".")
        result = False
        for i in range(len(parts) - 1):
            if ".".join(parts[i:]) in BLOCKED_DOMAINS:
                result = True
                break
        if len(self._cache) < 5000:
            self._cache[host] = result
        return result

    def interceptRequest(self, info: QWebEngineUrlRequestInfo) -> None:
        if not self.enabled:
            return
        if info.resourceType() == QWebEngineUrlRequestInfo.ResourceType.ResourceTypeMainFrame:
            return
        url = info.requestUrl()
        if url.scheme() not in ("http", "https"):
            return
        host = url.host().lower()
        first_party = info.firstPartyUrl().host().lower()
        if first_party and (host == first_party or host.endswith("." + first_party)):
            return
        blocked = self._domain_blocked(host)
        if not blocked:
            path = url.path().lower()
            blocked = any(p in path for p in BLOCKED_PATH_PARTS) and host != first_party
        if blocked:
            info.block(True)
            self.blocked += 1
