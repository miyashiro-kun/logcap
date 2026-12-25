"""Small Material Design 3 widgets for tkinter (anti-aliased with Pillow)."""
import tkinter as tk
import tkinter.font as tkfont
from PIL import Image, ImageDraw, ImageTk

PRIMARY, ON_PRIMARY = "#006A60", "#FFFFFF"
SECONDARY_CONTAINER, ON_SECONDARY_CONTAINER = "#CCE8E2", "#05201C"
SURFACE, SURFACE_CONTAINER = "#F4FBF8", "#E9EFED"
ON_SURFACE, ON_SURFACE_VARIANT, OUTLINE = "#161D1C", "#3F4947", "#6F7977"
DISABLED_BG, DISABLED_FG = "#DDE3E1", "#909896"
FONT = "Segoe UI"


def mix(a, b, t):
    """Blend colour a toward b (used for M3 state layers)."""
    return "#" + "".join(f"{round(int(a[i:i+2], 16)*(1-t) + int(b[i:i+2], 16)*t):02x}" for i in (1, 3, 5))


def rounded(w, h, r, fill, bg, outline=None, line=1):
    s = 4
    img = Image.new("RGB", (w*s, h*s), bg)
    ImageDraw.Draw(img).rounded_rectangle(
        (0, 0, w*s-1, h*s-1), r*s, fill=fill, outline=outline, width=line*s if outline else 0)
    return ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS))


class Card(tk.Canvas):
    """Rounded container; put children into .body."""
    def __init__(self, master, fill=SURFACE_CONTAINER, radius=16, pad=16):
        super().__init__(master, bg=master["bg"], highlightthickness=0, height=200, width=10)
        self.fill, self.radius, self.pad = fill, radius, pad
        self.body = tk.Frame(self, bg=fill)
        self.win = self.create_window(pad, pad, window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda e: self.configure(height=e.height + 2*pad))
        self.bind("<Configure>", self.draw)

    def draw(self, event):
        self.itemconfigure(self.win, width=event.width - 2*self.pad)
        self.image = rounded(event.width, event.height, self.radius, self.fill, self["bg"])
        self.delete("bg")
        self.create_image(0, 0, image=self.image, anchor="nw", tags="bg")
        self.tag_lower("bg")


class Clickable(tk.Canvas):
    """Base for pill buttons and chips: hover, press, focus and keyboard."""
    def __init__(self, master, text, command, height, radius):
        self.scale = master.winfo_fpixels("1i") / 96
        self.font = tkfont.Font(family=FONT, size=10, weight="bold")
        self.h, self.radius = round(height*self.scale), round(radius*self.scale)
        super().__init__(master, bg=master["bg"], highlightthickness=0,
                         height=self.h, takefocus=1, cursor="hand2")
        self.text, self.command, self.state = text, command, "normal"
        self.hover = self.pressed = self.focused = False
        for event, attr, value in (("<Enter>", "hover", True), ("<Leave>", "hover", False),
                                   ("<FocusIn>", "focused", True), ("<FocusOut>", "focused", False),
                                   ("<ButtonPress-1>", "pressed", True)):
            self.bind(event, lambda e, a=attr, v=value: self.set(a, v))
        self.bind("<ButtonRelease-1>", self.release)
        self.bind("<space>", lambda e: self.invoke())
        self.bind("<Return>", lambda e: self.invoke())
        self.bind("<Configure>", lambda e: self.draw())

    def set(self, attr, value):
        setattr(self, attr, value)
        self.draw()

    def release(self, event):
        self.set("pressed", False)
        if 0 <= event.x < self.winfo_width() and 0 <= event.y < self.h:
            self.invoke()

    def invoke(self):
        if self.state != "disabled":
            self.command()

    def config(self, **kw):
        if "state" in kw:
            self.state = str(kw.pop("state"))
            self.configure(cursor="arrow" if self.state == "disabled" else "hand2")
            self.draw()
        if kw:
            super().config(**kw)

    def paint(self, fill, fg, label, outline=None):
        w = max(self.winfo_width(), int(self["width"]))
        if self.state == "disabled":
            fill, fg, outline = DISABLED_BG, DISABLED_FG, None
        elif self.pressed or self.hover:
            fill = mix(fill, fg, 0.12 if self.pressed else 0.08)
        line = 1
        if self.focused and self.state != "disabled":
            outline, line = ON_SURFACE, 2
        self.image = rounded(w, self.h, self.radius, fill, self["bg"], outline, line)
        self.delete("all")
        self.create_image(0, 0, image=self.image, anchor="nw")
        self.create_text(w//2, self.h//2, text=label, fill=fg, font=self.font)


class Button(Clickable):
    STYLES = {"filled": (PRIMARY, ON_PRIMARY, None),
              "tonal": (SECONDARY_CONTAINER, ON_SECONDARY_CONTAINER, None),
              "outlined": (None, PRIMARY, OUTLINE)}

    def __init__(self, master, text, command, style="filled"):
        super().__init__(master, text, command, height=40, radius=20)
        self.style = style
        self.configure(width=self.font.measure(text) + round(48*self.scale))

    def draw(self):
        fill, fg, outline = self.STYLES[self.style]
        self.paint(fill or self["bg"], fg, self.text, outline)


class Chip(Clickable):
    """M3 filter chip bound to a BooleanVar."""
    def __init__(self, master, text, variable):
        super().__init__(master, text, self.toggle, height=32, radius=8)
        self.variable = variable
        self.configure(width=self.font.measure("✓  " + text) + round(32*self.scale))

    def toggle(self):
        self.variable.set(not self.variable.get())
        self.draw()

    def draw(self):
        if self.variable.get():
            self.paint(SECONDARY_CONTAINER, ON_SECONDARY_CONTAINER, "✓  " + self.text)
        else:
            self.paint(self["bg"], ON_SURFACE_VARIANT, self.text, OUTLINE)
