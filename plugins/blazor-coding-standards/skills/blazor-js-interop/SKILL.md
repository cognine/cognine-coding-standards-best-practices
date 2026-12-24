---
name: blazor-js-interop
description: Cognine's Blazor JavaScript interop standards - use JSInterop sparingly (prefer built-in Blazor features and MudBlazor), isolate JS in ES module files under wwwroot/js imported via IJSRuntime import into an IJSObjectReference after first render (never global window functions), always dispose the IJSObjectReference in DisposeAsync, and for JS-to-C# callbacks use DotNetObjectReference.Create with JSInvokable methods, unregister handlers in JS and dispose the DotNetObjectReference to release the GC root. Use whenever calling JavaScript from C#, calling C# from JavaScript, writing an interop module, or reviewing IJSRuntime usage. Complements the lifecycle hook that blocks global JS calls, interop before first render, and undisposed JS or .NET object references.
---

# Cognine Blazor — JavaScript Interop

Use JSInterop **sparingly** — only for browser APIs with no C# equivalent (clipboard, geolocation,
focus management) or third-party JS libraries. **Prefer Blazor's built-in capabilities and
MudBlazor components first.** A companion hook (`hooks/scripts/check_component_lifecycle.py`)
blocks the 🚫 items.

## Calling JavaScript from C#

- 🚫 **Isolate interop in dedicated JS module files**, never global functions on `window`.
  Modules prevent name collisions and load only when the component that needs them first renders.
  (The hook blocks `IJSRuntime.InvokeAsync/InvokeVoidAsync("someGlobal", ...)` — the only
  identifier allowed directly on `IJSRuntime` is `"import"`.)
- 🚫 Import modules in `OnAfterRenderAsync(firstRender)` — never in `OnInitialized(Async)` /
  `OnParametersSet(Async)` (DOM not ready; no JS runtime during prerendering).
- 🚫 **Always dispose the `IJSObjectReference`** in `DisposeAsync`, and declare
  `@implements IAsyncDisposable`.
- Module files are camelCase: `wwwroot/js/employeeInterop.js`.

```javascript
// wwwroot/js/employeeInterop.js — isolated JS module
export function focusElement(elementId) {
    const el = document.getElementById(elementId);
    if (el) el.focus();
}

export function copyToClipboard(text) {
    return navigator.clipboard.writeText(text);
}

export function scrollToTop() {
    window.scrollTo({ top: 0, behavior: 'smooth' });
}
```

```razor
@* EmployeeDetail.razor — import and use the module *@
@implements IAsyncDisposable
@inject IJSRuntime JS

@code {
    private IJSObjectReference? _jsModule;

    // Import the module after first render when the DOM is ready
    protected override async Task OnAfterRenderAsync(bool firstRender)
    {
        if (firstRender)
            _jsModule = await JS.InvokeAsync<IJSObjectReference>(
                "import", "./js/employeeInterop.js");
    }

    private async Task FocusFirstField()
        => await _jsModule!.InvokeVoidAsync("focusElement", "firstName");

    private async Task CopyIdToClipboard()
        => await _jsModule!.InvokeVoidAsync(
               "copyToClipboard", Employee.EmployeeId.ToString());

    // Always dispose to release the JS module reference
    public async ValueTask DisposeAsync()
    {
        if (_jsModule is not null)
            await _jsModule.DisposeAsync();
    }
}
```

In Blazor Server, `DisposeAsync` can run after the circuit has disconnected; wrap the module
disposal in `try { ... } catch (JSDisconnectedException) { }` so a closed tab doesn't log errors.

## Calling C# from JavaScript

Use **`DotNetObjectReference`** for two-way scenarios — browser events (resize, scroll) or
third-party library callbacks. Mark callable methods `[JSInvokable]`. 🚫 **Always dispose the
`DotNetObjectReference`** — otherwise it is a GC root that keeps the component alive.

```javascript
// wwwroot/js/resizeInterop.js
let dotNetRef = null;

export function registerResizeHandler(dotNetReference) {
    dotNetRef = dotNetReference;
    window.addEventListener('resize', onResize);
}

export function unregisterResizeHandler() {
    window.removeEventListener('resize', onResize);
    dotNetRef = null;
}

function onResize() {
    if (dotNetRef)
        dotNetRef.invokeMethodAsync('OnWindowResized', window.innerWidth);
}
```

```razor
@* C# component receiving the callback *@
@implements IAsyncDisposable
@inject IJSRuntime JS
@code {
    private IJSObjectReference?  _module;
    private DotNetObjectReference<ResizeAware>? _dotNetRef;
    private int _windowWidth;

    protected override async Task OnAfterRenderAsync(bool firstRender)
    {
        if (firstRender)
        {
            _module    = await JS.InvokeAsync<IJSObjectReference>(
                             "import", "./js/resizeInterop.js");
            _dotNetRef = DotNetObjectReference.Create(this);
            await _module.InvokeVoidAsync("registerResizeHandler", _dotNetRef);
        }
    }

    // [JSInvokable] makes this method callable from JavaScript
    [JSInvokable]
    public void OnWindowResized(int width)
    {
        _windowWidth = width;
        StateHasChanged();
    }

    public async ValueTask DisposeAsync()
    {
        if (_module is not null)
            await _module.InvokeVoidAsync("unregisterResizeHandler");
        _dotNetRef?.Dispose();   // Must dispose to release the GC root
        if (_module is not null)
            await _module.DisposeAsync();
    }
}
```

- Unregister JS-side handlers **before** disposing the `DotNetObjectReference`.
- `[JSInvokable]` methods are callable by any script on the page — validate their arguments and
  never expose sensitive operations through them.

## Review checklist

- [ ] Interop used only where Blazor/MudBlazor can't do the job.
- [ ] JS lives in modules under `wwwroot/js`; no global `window` functions called from C#.
- [ ] Modules imported in `OnAfterRenderAsync(firstRender)`.
- [ ] `IJSObjectReference` and `DotNetObjectReference` disposed; `@implements IAsyncDisposable`.
