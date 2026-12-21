import { useEffect, useRef, useState } from "react";
import { searchIngredients } from "./api";

type Option = { name: string; via: string | null };

type Props = { id: string; label: string; ariaLabel: string; value: string; onChange: (v: string) => void };

export default function NameInput({ id, label, ariaLabel, value, onChange }: Props) {
  const [options, setOptions] = useState<Option[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const typed = useRef(false); // only search after the person types, not after picking
  const listId = `${id}-list`;

  useEffect(() => {
    if (!typed.current) return;
    const q = value.trim();
    if (q.length < 2) { setOptions([]); setOpen(false); return; }
    let stale = false;
    const t = setTimeout(async () => {
      try {
        const res = await searchIngredients(q);
        if (stale) return;
        setOptions(res.map((r) => ({ name: r.name, via: r.via })));
        setActive(-1);
        setOpen(res.length > 0);
      } catch { if (!stale) { setOptions([]); setOpen(false); } }
    }, 200);
    return () => { stale = true; clearTimeout(t); };
  }, [value]);

  function pick(o: Option) {
    typed.current = false;
    onChange(o.name);
    setOpen(false);
    setActive(-1);
  }

  function onKey(e: React.KeyboardEvent) {
    if (e.key === "ArrowDown" && options.length) {
      e.preventDefault();
      setOpen(true);
      setActive((a) => (a + 1) % options.length);
    } else if (e.key === "ArrowUp" && open) {
      e.preventDefault();
      setActive((a) => (a <= 0 ? options.length - 1 : a - 1));
    } else if (e.key === "Enter" && open && active >= 0) {
      e.preventDefault();
      pick(options[active]);
    } else if (e.key === "Escape" && open) {
      e.preventDefault();
      setOpen(false);
    }
  }

  return (
    <div className="combo">
      <label htmlFor={id}>{label}</label>
      <input
        id={id} role="combobox" aria-label={ariaLabel} aria-expanded={open} aria-controls={listId} aria-autocomplete="list"
        aria-activedescendant={active >= 0 ? `${id}-opt-${active}` : undefined}
        autoComplete="off" value={value} placeholder="e.g. toor dal"
        onChange={(e) => { typed.current = true; onChange(e.target.value); }}
        onKeyDown={onKey} onBlur={() => setOpen(false)}
      />
      <ul id={listId} role="listbox" className="listbox" hidden={!open}>
        {options.map((o, i) => (
          <li key={o.name} id={`${id}-opt-${i}`} role="option" aria-selected={i === active}
              className={i === active ? "opt on" : "opt"} onMouseDown={(e) => { e.preventDefault(); pick(o); }}>
            {o.name}{o.via && <span className="via"> (also called “{o.via}”)</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}
