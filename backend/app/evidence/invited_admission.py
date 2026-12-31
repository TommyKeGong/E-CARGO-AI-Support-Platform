"""Optional invite-only bounded asynchronous waiting; no increase to active cap."""
from __future__ import annotations
import asyncio
from threading import BoundedSemaphore
from starlette.responses import JSONResponse

ACTIVE_LIMIT=2
WAITING_LIMIT=8
WAIT_SECONDS=3.0
BODY_LIMIT=32768 # Same as existing SDK transport maximum.
BODY_CHUNKS=256
BODY_SECONDS=3.0

class BoundedQueuedAdmission:
    def __init__(self,app,check_active):
        self.app=app
        self.check_active=check_active
        self.total=BoundedSemaphore(ACTIVE_LIMIT+WAITING_LIMIT)
        self.active=asyncio.BoundedSemaphore(ACTIVE_LIMIT)
    @staticmethod
    async def unavailable(scope,receive,send):
        return await JSONResponse({"status":"temporarily_unavailable"},status_code=503,headers={"Cache-Control":"no-store","Retry-After":"1"})(scope,receive,send)
    @staticmethod
    async def stop(task):
        if task is not None:
            if not task.done():task.cancel()
            try:return await task
            except asyncio.CancelledError:return None
            except Exception:return False
    async def __call__(self,scope,receive,send):
        if scope["type"]!="http":return await self.app(scope,receive,send)
        if not self.total.acquire(blocking=False):return await self.unavailable(scope,receive,send)
        acquired=False;acquire_task=None;watch=None
        try:
            # Read exactly one bounded ASGI request body before waiting so a
            # disconnected client can be noticed during the queue. No content
            # logged, and the original body is replayed exactly once to SDK.
            body=bytearray();chunks=0
            try:
                async with asyncio.timeout(BODY_SECONDS):
                    while True:
                        m=await receive()
                        if m["type"]=="http.disconnect":return
                        if m["type"]!="http.request":return
                        chunks+=1;part=m.get("body",b"")
                        if not isinstance(part,bytes) or chunks>BODY_CHUNKS:
                            return await JSONResponse({"status":"invalid_request"},status_code=400)(scope,receive,send)
                        if len(body)+len(part)>BODY_LIMIT:
                            return await JSONResponse({"status":"request_too_large"},status_code=413)(scope,receive,send)
                        body.extend(part)
                        if not m.get("more_body",False):break
            except TimeoutError:return await self.unavailable(scope,receive,send)
            acquire_task=asyncio.create_task(self.active.acquire())
            watch=asyncio.create_task(receive())
            done,_=await asyncio.wait((acquire_task,watch),timeout=WAIT_SECONDS,return_when=asyncio.FIRST_COMPLETED)
            if watch in done:return # disconnected or invalid extra body; no app invocation
            if acquire_task not in done:return await self.unavailable(scope,receive,send)
            acquired=bool(acquire_task.result())
            # Revalidate identity/expiry after queue wait, before SDK work.
            valid=await self.check_active() if scope.get("path")=="/mcp" else True
            if watch.done():return
            # A disconnect that won the scheduling race also aborts. Only a
            # cancelled pending watcher permits the buffered request dispatch.
            result=await self.stop(watch);watch=None
            if result is not None:return
            if not valid:return await JSONResponse({"status":"unauthorized"},status_code=401,headers={"Cache-Control":"no-store, private"})(scope,receive,send)
            delivered=False
            async def replay():
                nonlocal delivered
                if not delivered:
                    delivered=True
                    return {"type":"http.request","body":bytes(body),"more_body":False}
                return await receive()
            return await self.app(scope,replay,send)
        finally:
            try:
                try:
                    if watch is not None:await self.stop(watch)
                finally:
                    if acquire_task is not None and not acquired:
                        # If acquire raced with disconnect/cancellation, its
                        # successful result still owns a semaphore unit.
                        acquired=bool(await self.stop(acquire_task))
            finally:
                if acquired:self.active.release()
                self.total.release()
