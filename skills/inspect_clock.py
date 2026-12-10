
from pywinauto import Desktop

desktop = Desktop(backend="uia")

clock = desktop.window(
    handle=1901292
)

print("Outer Clock window:", clock.window_text())
print("Outer rectangle:", clock.rectangle())

try:
    children = clock.children()
    print(f"\nDirect children: {len(children)}")

    for index, child in enumerate(children):
        try:
            info = child.element_info

            print(
                f"\nCHILD {index}"
                f"\n  Type: {info.control_type}"
                f"\n  Name: {info.name!r}"
                f"\n  Automation ID: {info.automation_id!r}"
                f"\n  Class: {info.class_name!r}"
                f"\n  Rectangle: {child.rectangle()}"
            )

            for method_name in ("children", "descendants"):
                try:
                    controls = getattr(child, method_name)()
                    print(f"\n  {method_name}: {len(controls)}")

                    for control_index, control in enumerate(controls[:100]):
                        try:
                            ci = control.element_info
                            print(
                                f"    {control_index:03d} | "
                                f"{ci.control_type!r} | "
                                f"{ci.name!r} | "
                                f"{ci.automation_id!r} | "
                                f"{ci.class_name!r}"
                            )
                        except Exception as exc:
                            print(f"    Control error: {exc}")

                except Exception as exc:
                    print(f"  {method_name} error: {exc}")

        except Exception as exc:
            print(f"Child error: {exc}")

except Exception as exc:
    print("Clock inspection failed:", exc)

print("\nDiagnostic complete.")
