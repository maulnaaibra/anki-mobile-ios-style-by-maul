""












from __future__ import annotations

from aqt import gui_hooks, mw

from . import bars, events_state, live_weather, news, payload
from .actions import on_deck_options_menu, on_js_message, open_settings, settings_changed
from .panel import on_deck_browser, on_deck_browser_calendar, on_overview, on_page_loaded, refresh, release_shortcuts
from .phone import after_sync as publish_after_sync
from .phone import publish as publish_for_phone
from .planting import on_answer

mw.addonManager.setWebExports(__name__, r"(?:web|memory_forest/web)/.*")

news.started()
gui_hooks.state_did_change.append(release_shortcuts)




gui_hooks.deck_browser_will_render_content.append(on_deck_browser)
gui_hooks.deck_browser_will_render_content.append(on_deck_browser_calendar)
gui_hooks.overview_will_render_content.append(on_overview)

gui_hooks.webview_did_inject_style_into_page.append(on_page_loaded)


gui_hooks.webview_did_inject_style_into_page.append(bars.on_page_loaded)
gui_hooks.state_did_change.append(bars.on_state_change)
gui_hooks.webview_will_set_content.append(bars.on_will_set_content)
gui_hooks.reviewer_did_answer_card.append(on_answer)
gui_hooks.webview_did_receive_js_message.append(on_js_message)
live_weather.redraw_with(refresh)


gui_hooks.sync_will_start.append(events_state.sync_started)
gui_hooks.sync_did_finish.append(events_state.sync_finished)
gui_hooks.sync_did_finish.append(payload.after_sync)


gui_hooks.collection_did_load.append(payload.collection_loaded)


gui_hooks.sync_will_start.append(publish_for_phone)
gui_hooks.sync_did_finish.append(publish_after_sync)
