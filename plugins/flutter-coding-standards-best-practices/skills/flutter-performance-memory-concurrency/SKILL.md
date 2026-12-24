---
name: flutter-performance-memory-concurrency
description: >
  Apply this skill when writing or reviewing Flutter code for performance,
  memory management, collections, or concurrency. Use it when a user asks why a
  screen rebuilds too often or janks, how to build long lists, when to use
  Isolates, how to avoid memory leaks, how to dispose controllers, or how to run
  futures in parallel. Also trigger when reviewing build() methods, lists,
  animations, or Streams.
---

# Flutter Performance, Memory & Concurrency

Covers: collections idioms, concurrency, memory management, performance —
mapped to §8, §9, §10 and §15 of the Flutter Coding Standards document.

---

## Collections & cascade idioms (§8)

Reference idioms from the standard: `list.whereType<User>().map((e) => e.id)`,
`list.where((x) => x.active).map((x) => x.name)`, the cascade `Car()..color = 'blue'..start()`,
and an extension-based `let` for null-aware chaining.

## Concurrency (§9)

| Need | Use |
|---|---|
| Run tasks concurrently | `Future.wait([task1, task2])` |
| Reactive loops | `await for (var item in stream)` |
| Heavy background work | `Isolate.run(() => complexTask())` |
| Reactive data flow | `StreamController` / `Stream` |

```dart
// ❌ sequential and chained
final a = await taskA();
final b = await taskB();
// ✅
final results = await Future.wait([taskA(), taskB()]);
```

## Memory management (§10)

- `late final db = initDb();` for lazy initialization.
- `WeakReference(listener)` to avoid strong reference cycles.
- `dispose()` always cancels streams and closes controllers.
- `const` reduces allocations in the widget tree.

```dart
// ❌ leak
class _S extends State<W> { final _c = TextEditingController(); }
// ✅
class _S extends State<W> {
  final _c = TextEditingController();
  @override
  void dispose() { _c.dispose(); super.dispose(); }
}
```

## Performance (§15)

| Rule | Example |
|---|---|
| `const` for static widgets | `const Text('Hi')` |
| Lazy lists | `ListView.builder` |
| Pure `build()` | no heavy logic or allocations inside |
| Isolate expensive paints | `RepaintBoundary` |
| Offload heavy compute | Isolates |
| Avoid costly widgets | no `Opacity`/`Clip` when a color/shape works |
| Fewer global keys / rebuilds | targeted providers |

```dart
// ❌
ListView(children: items.map(ItemTile.new).toList());
Widget build(BuildContext c) { final data = jsonDecode(raw); ... }
// ✅
ListView.builder(itemCount: items.length, itemBuilder: (_, i) => ItemTile(items[i]));
```

---

### Performance / Memory Checklist (per PR)

| Check | Status |
|---|---|
| Independent futures run via `Future.wait` (§9) | ☐ |
| Heavy work offloaded to `Isolate.run` (§9, §15) | ☐ |
| Controllers/subscriptions disposed (§10) | ☐ |
| Lazy init / WeakReference used where relevant (§10) | ☐ |
| `const` constructors on static widgets (§15) | ☐ |
| Long lists use `ListView.builder` (§15) | ☐ |
| `build()` is pure (§15) | ☐ |
| `RepaintBoundary` on complex animations/paints (§15) | ☐ |
| No unnecessary `Opacity`/`Clip` (§15) | ☐ |
| Global keys / large rebuilds minimized (§15) | ☐ |
