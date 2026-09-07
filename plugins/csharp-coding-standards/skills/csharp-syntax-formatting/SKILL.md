---
name: csharp-syntax-formatting
description: Cognine C# syntax formatting rules covering layout conventions, string concatenation vs StringBuilder, var/implicit typing, using statements, object initializers, brace placement, tabbing/alignment, #region rules, method argument line-wrapping, for-loop spacing, and ternary operator formatting. Use this skill whenever writing, generating, formatting, or reviewing C# (.cs) code, especially when the user asks to "format," "clean up," "fix style," or "review" C# code, or when producing any nontrivial C# snippet or file.
---

# Cognine C# Syntax Formatting

Source: Cognine C# Coding Standards & Best Practices Guide, AzureApps Practice, v1.0, Section 1.5.

Apply every rule below to C# you write. When reviewing existing C#, flag violations with the
specific rule number so they're easy to reference in a PR comment.

## 1.5.1 Layout conventions

- Use default code editor settings: smart indenting, four-character indents, tabs saved as spaces.
- One statement per line. One declaration per line.
- Indent un-auto-indented continuation lines one tab stop (4 spaces).
- At least one blank line between method definitions and property definitions.

## 1.5.2 String data type

- Use `StringBuilder` for loops/large amounts of text concatenation.
- Use the `+` operator only for short, one-off string concatenation.

```csharp
// Legal — StringBuilder for repeated/large concatenation
var phrase = "lalalalalalal";
var manyPhrases = new StringBuilder();
for (var i = 0; i < 10000; i++)
{
    manyPhrases.Append(phrase);
}

// Illegal — += in a loop
String manyPhrases = String.Empty;
for (var i = 0; i < 10000; i++)
{
    manyPhrases += phrase;
}

// Legal — short concatenation with +
string displayName = nameList[n].LastName + ", " + nameList[n].FirstName;

// Illegal — StringBuilder for a trivial one-off concatenation
var displayName = new StringBuilder();
displayName.Append(nameList[n].LastName);
displayName.Append(", ");
displayName.Append(nameList[n].FirstName);
```

## 1.5.3 Implicitly typed local variables (`var`)

- Use `var` when the type is obvious from the right-hand side.
- Never use `var` in place of `dynamic`, and never use it when the right side hides the type
  (e.g. a bare `Console.ReadLine()` that the reader can't tell is a `string`).

```csharp
// Legal
var description = "This is clearly a string.";
var id = 27;
var input = Convert.ToInt32(Console.ReadLine());

// Illegal — the type isn't obvious from the call alone in context
var input = Console.ReadLine();
```

## 1.5.4 `using` statement

- Replace a `try/finally` whose `finally` only calls `Dispose()` with a `using` statement.

```csharp
// Legal
using (Font buttonFont = new Font("Arial", 10.0f))
{
    byte charset = buttonFont.GdiCharSet;
}

// Illegal — manual try/finally Dispose
Font buttonFont = new Font("Arial", 10.0f);
try
{
    byte charset = buttonFont.GdiCharSet;
}
finally
{
    if (buttonFont != null)
    {
        ((IDisposable)buttonFont).Dispose();
    }
}
```

## 1.5.5 `new` operator — object initializers

```csharp
// Legal
var instance = new ExampleClass
{
    Name = "Desktop", ID = 37414,
    Location = "Redmond", Age = 2.3
};

// Illegal — property-by-property assignment after new()
var instance = new ExampleClass();
instance.Name = "Desktop";
instance.ID = 37414;
instance.Location = "Redmond";
instance.Age = 2.3;
```

## 1.5.6 Code blocks — brace alignment

**Rule:** opening and closing braces of a code block must line up in the same vertical column.

```csharp
// Legal
if (SomeTest())
{
    // execute conditional processing here
}
else
{
    // execute conditional processing here
}

// Illegal — opening brace on the same line as the statement ("Egyptian" braces),
// and "} else" on one line
if (SomeTest()) {
    // execute conditional processing here
} else
{
    // execute conditional processing here
}
```

## 1.5.7 Tabbing — variable initialization

**Rule:** never pad/tab-align the `=` sign across multiple declarations.

```csharp
// Legal
string firstName = String.Empty;
SqlDataReader dr = null;
int rowCount = 0;

firstName = "Joe";
dr = new SqlDataReader();

// Illegal — equals signs artificially aligned with extra whitespace
string firstName                                          = String.Empty;
SqlDataReader dr                                          = null;
int rowCount                                                     = 0;
```

## 1.5.8 / 1.5.9 / 1.5.10 `#region` rules

- Regions must line up in the same vertical plane as the code they contain (1.5.8).
- Regions **cannot be nested** (1.5.9).
- Regions may only wrap **functions, constructors, and properties** (1.5.10).
  - Never use regions for constants.
  - Never use regions for member variables.
  - Avoid regions inside a method body.
  - Avoid regions altogether whenever possible — prefer well-named, well-organised code.

```csharp
// Legal
#region Method Default Values
public void DefaultValues()
{
    int index = 0;
    string firstName = String.Empty;
}
#endregion

// Illegal — nested region
#region SampleMethod
private void SampleMethod()
{
    // do stuff here
    #region NestedRegion   // ✗ nesting is illegal
    // this is illegal
    #endregion
}
#endregion

// Illegal — region wrapping member variables/constants
#region Member Variables
private long _myMember;    // ✗ regions must not wrap fields
#endregion
```

## 1.5.11 Method arguments

1. If a signature/call doesn't fit the visible viewport, put **each argument on its own
   indented line**, with the closing `)` on its own line. Applies to both declarations and
   call sites.
2. Avoid more than **5 parameters**.
3. Replace parameter lists over 5 items with a `class`/`record` parameter object.

```csharp
// Legal
private void SomeMethod(
    string firstName,
    string lastName,
    string ssn,
    string clientUrl)
{
    // do stuff
}

this.SomeMethod(
    "Joe",
    "Blow",
    this._ssn,
    this._clientUrl);

// Illegal — everything crammed on one line
private void SomeMethodWithLotsOfArgs(string firstName, string lastName, string ssn, string clientUrl)
{
    // do stuff
}
```

| ✔ Legal pattern | ✘ Illegal pattern |
|---|---|
| One param per line when long | All params on one line |
| Closing `)` on its own line | Closing `)` immediately after last param |
| Max 5 parameters | 6+ raw parameters |
| Use a class/record param object | Long raw parameter lists repeated across signatures |
| Object init: aligned `=` signs | All properties on one line, no alignment |

## 1.5.12 `for` loops

**Rule:** put a space after each `;` in the `for` clause: `for (initialiser; condition; iterator)`.
Declare the loop variable **inline** inside the `for` clause — never declare it separately
beforehand.

```csharp
// Legal
for (var index = 0; index < args.Length; index++)
{
    // process args[index]
}

foreach (var arg in args)   // prefer foreach when you don't need the index
{
    // process arg
}

// Illegal — no spaces, and loop variable declared outside the for clause
for (var index=0;index<args.Length;index++) { }

var index = 0;
for (index = 0; index < args.Length; index++) { }
```

Key points:
- Always declare the loop variable inline with `var` inside the `for` clause.
- Prefer `foreach` over `for` when the index itself isn't needed.
- Keep loop bodies short — extract complex logic into a named helper method.
- Never modify the collection you're iterating inside a `foreach` loop.

## 1.5.13 Ternary operator

1. A ternary that fits on one line may stay on one line.
2. If it's too long, break across exactly three lines:
   - Line 1 — assignment + opening parenthesis
   - Line 2 — `condition ? true-branch`
   - Line 3 — `: false-branch`
3. Never pad extra whitespace around `= < > ? :`.
4. Never nest ternaries — use `if`/`else` instead.

```csharp
// Legal — single line
bool isNull = (GetDropDownControl() == null) ? true : false;

// Legal — multi-line, ? and : lead their own line
GetDropDownControl().Items[index].Value = (
    (index < 12)
        ? String.Format("{0} {1}", (i % 12), times[0])
        : String.Format("{0} {1}", (i % 12), times[1])
    );

// Preferred modern alternative for null checks
var value = GetDropDownControl()?.Value ?? string.Empty;

// Illegal — nested ternary, and excessive spacing
var result = (a ? b : c) ? d : e;   // never nest
```

Prefer the null-coalescing operator (`??`) over a ternary for null checks, and the
null-conditional operator (`?.`) to safely access members that may be null.
