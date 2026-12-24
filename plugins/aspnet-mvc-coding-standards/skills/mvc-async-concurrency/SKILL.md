---
name: mvc-async-concurrency
description: Cognine's async, cancellation, and concurrency rules for ASP.NET Core MVC request-processing code - every public service method doing async I/O accepts a CancellationToken and propagates it to EF Core, HttpClient, file and messaging calls; never .Result, .Wait() or GetAwaiter().GetResult(); no async void except framework event handlers; no Task.Run() wrapping of I/O; Task by default, ValueTask only when profiling proves it; no fire-and-forget work (use a hosted/background service or queue); explicit safety for shared mutable state. Use this skill whenever writing or reviewing async methods, controllers, services, repositories, background work, or anything touching CancellationToken, Task, ValueTask, locks, or shared state. Complements the async/data-access hook that blocks sync-over-async, async void, Task.Run and fire-and-forget calls in request code.
---

# Cognine ASP.NET Core MVC — Async, Cancellation & Concurrency

The service/controller pattern in this standard already passes `CancellationToken`. These rules
make that practice **mandatory for all new asynchronous I/O code**. A companion hook
(`hooks/scripts/check_async_dataaccess.py`) blocks the patterns marked 🚫.

## Cancellation

- Every **public application/service method that performs asynchronous I/O** accepts a
  `CancellationToken` when the operation can be cancelled — conventionally the last parameter,
  `CancellationToken ct = default`.
- **Propagate the request token** all the way down: controller action → service → repository →
  EF Core (`ToListAsync(ct)`, `SaveChangesAsync(ct)`), `HttpClient` (`GetAsync(url, ct)`), file
  I/O, messaging. A token that stops at the service layer protects nothing.
- MVC binds the request-aborted token automatically when an action declares
  `CancellationToken ct`.

```csharp
// ✅ Token flows from the HTTP request to the database
public async Task<IActionResult> Index(CancellationToken ct)
{
    var result = await _employeeService.GetPagedAsync(new EmployeeFilterDto(), ct);
    return View(_mapper.Map<EmployeeListViewModel>(result));
}
```

## Never block on async code

| 🚫 Never in request-processing code | ✅ Instead |
|---|---|
| `task.Result`, `SomethingAsync().Result` | `await SomethingAsync(ct)` |
| `task.Wait()` | `await task` |
| `SomethingAsync().GetAwaiter().GetResult()` | `await SomethingAsync(ct)` |

Blocking ties up thread-pool threads and can deadlock or starve the server under load.
(Startup code in `Program.cs` and test code are outside "request processing" and are not checked
by the hook, but `await` is still preferred there.)

## async void

🚫 No `async void` methods — exceptions escape and crash the process, and callers cannot await
them. The only exception is a **framework-required event handler** with the
`(object sender, XxxEventArgs e)` signature. Everything else returns `Task`.

## Task.Run

🚫 Do not wrap ordinary asynchronous I/O in `Task.Run()` "to make it async". ASP.NET Core
request handlers use naturally asynchronous APIs; `Task.Run` just moves the work to another
thread-pool thread and adds overhead. (The hook blocks `Task.Run` in controllers, Application
services, and Infrastructure code.)

## Task vs ValueTask

Default to **`Task` / `Task<T>`** for application and service methods. Use `ValueTask` only when
profiling demonstrates a meaningful benefit **and** the API contract supports it (callers never
await it twice or store it).

## No fire-and-forget

🚫 Never start work from a controller or service that is meant to keep running after the request
ends — e.g. `_ = SendWelcomeEmailAsync(user);` or an un-awaited `Task.Run(...)`. The request scope
(and its DbContext) is disposed under it, and failures vanish silently.

Use a managed mechanism instead:

```csharp
// Web/Infrastructure or Infrastructure/Background — a queued background service
public interface IBackgroundWorkQueue
{
    ValueTask QueueAsync(Func<IServiceProvider, CancellationToken, Task> work, CancellationToken ct = default);
}

// The controller/service enqueues; a BackgroundService (IHostedService) dequeues, creates
// its own DI scope, executes, and logs failures.
await _workQueue.QueueAsync((sp, token) =>
    sp.GetRequiredService<IMailService>().SendWelcomeAsync(userId, token), ct);
```

(For cross-process durability use the organisation's approved queue/messaging service.)

## Shared mutable state

Requests run concurrently — never assume sequential execution. For shared mutable state prefer,
in order: immutable data → scoped services (one instance per request) → concurrent collections
(`ConcurrentDictionary<,>`) → explicit synchronization (`SemaphoreSlim` with `await
WaitAsync(ct)`, not `lock` around `await`). Never store request data in a Singleton's fields.

## Review checklist

- [ ] Every public async I/O method accepts and propagates a `CancellationToken`.
- [ ] No `.Result`, `.Wait()`, `GetAwaiter().GetResult()` in request code.
- [ ] No `async void` except event handlers.
- [ ] No `Task.Run` around I/O; no fire-and-forget (`_ = XxxAsync(...)`).
- [ ] `ValueTask` only with profiling evidence.
- [ ] Shared state is immutable, scoped, concurrent, or explicitly synchronized.
