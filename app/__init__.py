def __getattr__(name):
    if name != "routers":
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

    from app.handlers import router as handlers_router
    from app.admins import router as admins_router
    from app.callbacks import router as callbacks_router
    from app.inline import router as inline_router

    routers = [inline_router, admins_router, callbacks_router, handlers_router]
    globals()[name] = routers
    return routers