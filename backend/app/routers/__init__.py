"""Router registry.

Coordinator owns this file. Each slice adds its router import + registration
in the list below; do not edit the imported router modules' __all__ from here.
"""

from fastapi import FastAPI


def register_routers(app: FastAPI) -> None:
    """Import and include every router here, in dependency order."""
    from app.routers.chat import router as chat_router
    from app.routers.health import router as health_router
    from app.routers.market import router as market_router
    from app.routers.portfolio import router as portfolio_router
    from app.routers.watchlist import router as watchlist_router

    app.include_router(health_router)
    app.include_router(market_router)
    app.include_router(portfolio_router)
    app.include_router(watchlist_router)
    app.include_router(chat_router)