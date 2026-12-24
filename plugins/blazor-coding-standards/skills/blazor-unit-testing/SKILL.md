---
name: blazor-unit-testing
description: Cognine's Blazor component testing standards with bUnit - render components in a lightweight test context (no browser) with xUnit or MSTest, verify rendered markup for given parameters, EventCallback invocation, user interactions and async data loading (WaitForState / WaitForAssertion), register mocked services, cover loading, data and error states, and meet coverage floors (shared/common components 90%, domain components 80%, pages 60% plus Playwright end-to-end, layouts 40%). Use whenever writing, generating or reviewing tests for Blazor components, adding a component or page (tests ship in the same branch), fixing a component bug (regression test), or setting coverage gates.
---

# Cognine Blazor — Unit Testing with bUnit

bUnit renders components in a lightweight test context — **no browser, no web server** — and runs
as ordinary xUnit or MSTest tests in milliseconds. Verify that a component:

- renders the correct HTML for given parameters,
- fires `EventCallback`s correctly,
- responds to interactions (clicks, input changes),
- handles async data loading — **loading, data, and error** states.

New components and pages ship **with their bUnit tests in the same branch**; bug fixes include a
**regression test**.

## Rendering, parameters, interactions

```csharp
// Tests/Components/EmployeeCardTests.cs
public class EmployeeCardTests : TestContext
{
    private readonly EmployeeDto _testEmployee = new()
    {
        EmployeeId     = 42,
        FullName       = "Jane Smith",
        DepartmentName = "Engineering"
    };

    [Fact]
    public void EmployeeCard_RendersFullName()
    {
        var cut = RenderComponent<EmployeeCard>(
            p => p.Add(c => c.Employee, _testEmployee));

        cut.Find("h4").TextContent.Should().Be("Jane Smith");
    }

    [Fact]
    public void EmployeeCard_IsReadOnly_HidesActionButtons()
    {
        var cut = RenderComponent<EmployeeCard>(p => p
            .Add(c => c.Employee, _testEmployee)
            .Add(c => c.IsReadOnly, true));

        // Action buttons should not be present when IsReadOnly = true
        cut.FindAll("button").Should().BeEmpty();
    }

    [Fact]
    public async Task EmployeeCard_DeleteButton_InvokesCallbackWithEmployeeId()
    {
        var capturedId = 0;

        var cut = RenderComponent<EmployeeCard>(p => p
            .Add(c => c.Employee, _testEmployee)
            .Add(c => c.OnDeleteConfirmed,
                 EventCallback.Factory.Create<int>(this, id => capturedId = id)));

        // Click the delete button
        await cut.Find("button[data-action='delete']").ClickAsync(new MouseEventArgs());

        capturedId.Should().Be(42);
    }
}
```

Components that inject services (e.g. `IDialogService`, `NavigationManager`) need those services
registered in `Services` before rendering — mock your own interfaces; bUnit provides fakes for
`NavigationManager` and `IJSRuntime` (`JSInterop.Mode = JSRuntimeMode.Loose` or explicit
`JSInterop.SetupModule("./js/employeeInterop.js")`).

## Testing async data loading

Data loaded in `OnInitializedAsync` completes **after** the first render. Use bUnit's
`WaitForState` / `WaitForAssertion` before asserting.

```csharp
public class EmployeeListTests : TestContext
{
    [Fact]
    public async Task EmployeeList_LoadsAndDisplaysEmployees()
    {
        // Arrange — register a mock service that completes later, so the loading state is observable
        var tcs = new TaskCompletionSource<IList<EmployeeDto>>();
        var serviceMock = new Mock<IEmployeeService>();
        serviceMock.Setup(s => s.GetAllAsync(default)).Returns(tcs.Task);
        Services.AddSingleton(serviceMock.Object);

        // Act — render the component (OnInitializedAsync starts but is not awaited yet)
        var cut = RenderComponent<EmployeeList>();

        // The component is initially in loading state
        cut.Find(".loading-spinner").Should().NotBeNull();

        tcs.SetResult([
            new EmployeeDto { EmployeeId = 1, FullName = "Jane Smith" },
            new EmployeeDto { EmployeeId = 2, FullName = "John Doe" }
        ]);

        // Wait for the async load to complete and the list to appear
        cut.WaitForState(() => cut.FindAll(".employee-card").Count == 2);

        // Assert final state
        cut.FindAll(".employee-card").Should().HaveCount(2);
        cut.FindAll(".employee-card")[0].TextContent.Should().Contain("Jane Smith");
    }

    [Fact]
    public void EmployeeList_ServiceThrows_ShowsErrorMessage()
    {
        var serviceMock = new Mock<IEmployeeService>();
        serviceMock.Setup(s => s.GetAllAsync(default))
                   .ThrowsAsync(new HttpRequestException("Service unavailable"));
        Services.AddSingleton(serviceMock.Object);

        var cut = RenderComponent<EmployeeList>();

        cut.WaitForAssertion(() =>
            cut.Find(".alert-danger").TextContent.Should().Contain("Could not load"));
    }
}
```

Notes:
- A mock that returns an already-completed task finishes loading *before* the first assertion, so
  the loading state can't be observed — use a `TaskCompletionSource` as above when the test asserts
  on the loading state.
- `WaitForState` returns when the predicate is true; `WaitForAssertion` retries an assertion that
  may throw (use it when the element might not exist yet — `Find` throws if it's missing).
- Test the **three states** for every data-loading component: loading, empty, error (+ retry).
- Name tests `Component_Scenario_ExpectedResult`.
- bUnit 1.x uses `TestContext` / `RenderComponent`; bUnit 2.x renames these to `BunitContext` /
  `Render`. Follow the version the solution uses.

## Coverage requirements

| Component type | Minimum | Notes |
|---|---|---|
| Shared / Common components | **90%** | Used everywhere — must be thoroughly tested |
| Domain components (EmployeeCard etc.) | **80%** | Core UI logic — test all parameter combinations |
| Page components | **60%** | Integration tests via Playwright cover the end-to-end flow |
| Layout components | **40%** | Primarily structural — visual testing covers the rest |

## Review checklist

- [ ] Every new component/page has bUnit tests in the same branch; bug fixes have a regression test.
- [ ] Parameters, callbacks, interactions, and loading/empty/error states covered.
- [ ] Async tests use `WaitForState`/`WaitForAssertion`, not `Task.Delay`.
- [ ] Coverage floors met per component type.
