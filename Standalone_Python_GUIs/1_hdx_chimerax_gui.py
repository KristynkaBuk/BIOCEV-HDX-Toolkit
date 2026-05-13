"""
============================================================================
CHIMERAX HDX MATRIX GENERATOR (BIOCEV)
============================================================================
Description:
A GUI tool to automate the mapping of Hydrogen-Deuterium Exchange (HDX)
time-course data onto 3D protein structures in UCSF ChimeraX.

Key Features:
- Lightning Fast Loading: Writes array data to a dedicated .defattr file
  bypassing slow command-line iteration.
- Matrix Grid: Perfectly sorts and tiles models by Condition (Rows)
  and Time (Columns).
- Rainbow Reference: Optional N->C terminal sequence rainbow model to
  act as a structural map for the heatmap data.
============================================================================
"""

import tkinter as tk
from tkinter import filedialog, messagebox
import os
import platform
import subprocess
import re

file_records = []


def browse_pdb():
    """Opens file dialog for the user to select the master structure."""
    filename = filedialog.askopenfilename(
        title="Select Protein Structure",
        filetypes=[("Structure Files", "*.pdb *.cif *.pse"), ("All Files", "*.*")],
    )
    if filename:
        entry_pdb.delete(0, tk.END)
        entry_pdb.insert(0, filename)


def parse_filename(filename):
    """Parses the time and condition directly from the filename."""
    base = os.path.basename(filename)
    match = re.search(r"_(\d+)_(\d+)\.(txt|csv)$", base)
    if match:
        return match.group(1), match.group(2)

    numbers = re.findall(r"\d+", base)
    if len(numbers) >= 2:
        return numbers[-2], numbers[-1]
    elif len(numbers) == 1:
        return numbers[0], "Unknown"
    return "Unknown", "Unknown"


def add_files():
    """Tags selected files with the active Chain and Offset, then queues them."""
    chain = entry_chain.get().strip()
    try:
        offset = int(entry_offset.get().strip())
    except ValueError:
        messagebox.showerror("Error", "PDB Start Residue must be an integer.")
        return

    if not chain:
        messagebox.showerror(
            "Error", "Please enter a Target Chain before adding files."
        )
        return

    filenames = filedialog.askopenfilenames(
        title=f"Select HDX Data Files for Chain {chain}",
        filetypes=[
            ("Text Files", "*.txt"),
            ("CSV Files", "*.csv"),
            ("All Files", "*.*"),
        ],
    )

    if filenames:
        for f in filenames:
            if not any(record["path"] == f for record in file_records):
                time_val, cond_val = parse_filename(f)
                record = {
                    "path": f,
                    "chain": chain,
                    "offset": offset,
                    "time": time_val,
                    "condition": cond_val,
                }
                file_records.append(record)
                listbox_files.insert(
                    tk.END,
                    f"Chain {chain} | Offset {offset} | {time_val}s | Cond {cond_val} | {os.path.basename(f)}",
                )


def clear_files():
    """Wipes the queue."""
    file_records.clear()
    listbox_files.delete(0, tk.END)


def generate_script():
    """Core Engine: Parses data, scales colors, writes .defattr and .cxc scripts."""
    pdb_input = entry_pdb.get().strip()
    if not pdb_input or not file_records:
        messagebox.showerror("Error", "Please select a PDB file and add HDX data.")
        return

    # Smart Routing
    output_dir = os.path.dirname(pdb_input)
    if not output_dir:
        output_dir = os.path.dirname(file_records[0]["path"])
    pdb_base_name = os.path.splitext(os.path.basename(pdb_input))[0]

    # --- 1. AUTO-SCALE LOGIC ---
    global_min, global_max = float("inf"), float("-inf")
    for record in file_records:
        try:
            with open(record["path"], mode="r") as file:
                for line in file:
                    parts = line.split()
                    if len(parts) >= 2:
                        try:
                            val = float(parts[1])
                            if val < global_min:
                                global_min = val
                            if val > global_max:
                                global_max = val
                        except ValueError:
                            pass
        except Exception:
            pass

    if global_min == float("inf"):
        calc_min, calc_max = -10, 10
    elif global_min < 0:
        max_abs = max(abs(global_min), abs(global_max))
        calc_min, calc_max = -max_abs, max_abs
    else:
        calc_min, calc_max = global_min, global_max

    # --- 2. SETUP PALETTE & KEY LOGIC ---
    if var_palette.get() == "Rainbow":
        pal_string = "blue:cyan:green:yellow:red"
        key_string = f"blue:{calc_min:.1f} cyan:{calc_min/2:.1f} green:0.0 yellow:{calc_max/2:.1f} red:{calc_max:.1f}"
    else:
        pal_string = "blue:white:red"
        key_string = f"blue:{calc_min:.1f} white:0.0 red:{calc_max:.1f}"

    # --- 3. SORT MATRIX ---
    unique_times = set(r["time"] for r in file_records)
    unique_conds = set(r["condition"] for r in file_records)
    sort_key = lambda x: int(x) if str(x).isdigit() else float("inf")
    sorted_times = sorted(list(unique_times), key=sort_key)
    sorted_conds = sorted(list(unique_conds), key=sort_key)

    model_map = {}
    ordered_mids = []
    current_model_id = 2

    # --- 4. BUILD CHIMERAX SCRIPT ---
    cxc_lines = [
        "# --- DYNAMIC HDX MATRIX VISUALIZATION ---",
        "close all",
        f'open "{pdb_input.replace(chr(92), "/")}"',
    ]

    # Add N->C Sequence Rainbow Reference if requested
    if var_ref_rainbow.get():
        ref_mid = str(current_model_id)
        ordered_mids.append(ref_mid)
        cxc_lines.append(f"combine #1 name Reference_N_to_C modelId #{ref_mid}")
        cxc_lines.append(f"color rainbow #{ref_mid}")
        current_model_id += 1

    # Clone HDX models
    for cond in sorted_conds:
        for t in sorted_times:
            mid_str = str(current_model_id)
            model_map[(t, cond)] = mid_str
            ordered_mids.append(mid_str)
            cxc_lines.append(f"combine #1 name Cond{cond}_{t}s modelId #{mid_str}")
            current_model_id += 1

    cxc_lines.extend(["close #1", "hide atoms", "show cartoons"])

    # --- 5. BUILD ATTRIBUTE FILE (.defattr) ---
    defattr_lines = [
        "attribute: hd_exchange",
        "match mode: 1-to-1",
        "recipient: residues",
    ]

    for record in file_records:
        mid_str = model_map[(record["time"], record["condition"])]
        chain = record["chain"]
        offset = record["offset"]

        try:
            with open(record["path"], mode="r") as file:
                for line in file:
                    parts = line.split()
                    if len(parts) >= 2:
                        pdb_res_num = int(parts[0]) + offset - 1
                        defattr_lines.append(
                            f"\t#{mid_str}/{chain}:{pdb_res_num}\t{float(parts[1])}"
                        )
        except Exception as e:
            messagebox.showerror("File Error", f"Could not read {record['path']}: {e}")
            return

    defattr_filename = os.path.join(output_dir, f"{pdb_base_name}_hdx.defattr").replace(
        "\\", "/"
    )
    with open(defattr_filename, "w") as f:
        f.write("\n".join(defattr_lines))

    # --- 6. APPLY COLORS ---
    cxc_lines.append(f"\n# --- LOAD ATTRIBUTES AND COLOR ---")
    cxc_lines.append(f'open "{defattr_filename}"')

    hdx_mids = [
        m for m in ordered_mids if m != (str(2) if var_ref_rainbow.get() else None)
    ]
    for mid_str in hdx_mids:
        cxc_lines.append(f"color #{mid_str} black")
        cxc_lines.append(
            f"color byattribute hd_exchange #{mid_str} palette {pal_string} range {calc_min},{calc_max} novalue black"
        )

    # --- 7. TILING AND UI ---
    cxc_lines.append("\n# --- GRID LAYOUT AND UI ---")
    num_cols = len(sorted_times) + (1 if var_ref_rainbow.get() else 0)
    cxc_lines.append(f"tile #{','.join(ordered_mids)} columns {num_cols}")

    cxc_lines.append(f"alias show_key key {key_string} labelColor black")
    cxc_lines.append("alias hide_key ~key")
    cxc_lines.append('buttonpanel Legend add "Show Legend" command show_key')
    cxc_lines.append('buttonpanel Legend add "Hide Legend" command hide_key')

    cxc_lines.append("set bgColor white")
    cxc_lines.append("view")

    # --- 8. SAVE AND LAUNCH ---
    output_filename = os.path.join(output_dir, f"{pdb_base_name}_matrix_timecourse.cxc")
    with open(output_filename, "w") as f:
        f.write("\n".join(cxc_lines))

    try:
        if platform.system() == "Darwin":
            subprocess.run(["open", output_filename])
        elif platform.system() == "Windows":
            os.startfile(output_filename)
        else:
            subprocess.run(["chimerax", output_filename])
    except Exception as e:
        messagebox.showwarning("Launch Error", f"Error launching ChimeraX: {e}")


# ==========================================
# BUILD THE GUI WINDOW
# ==========================================
root = tk.Tk()
root.title("ChimeraX HDX Matrix Generator")
root.geometry("650x480")
root.config(padx=20, pady=20)

frame_top = tk.Frame(root)
frame_top.pack(fill="x", pady=(0, 15))

tk.Label(
    frame_top, text="1. Select PDB / Local Structure:", font=("Arial", 10, "bold")
).grid(row=0, column=0, sticky="w", columnspan=2)
frame_pdb = tk.Frame(frame_top)
frame_pdb.grid(row=1, column=0, sticky="w", pady=(2, 10), columnspan=2)
entry_pdb = tk.Entry(frame_pdb, width=30)
entry_pdb.pack(side="left", padx=(0, 5))
tk.Button(frame_pdb, text="Browse", command=browse_pdb).pack(side="left")

tk.Label(frame_top, text="HDX Color Palette:", font=("Arial", 10, "bold")).grid(
    row=2, column=0, sticky="w", pady=(5, 2)
)
var_palette = tk.StringVar(value="Blue-White-Red")
tk.Radiobutton(
    frame_top, text="Blue-White-Red", variable=var_palette, value="Blue-White-Red"
).grid(row=3, column=0, sticky="w")
tk.Radiobutton(
    frame_top, text="Rainbow (Blue to Red)", variable=var_palette, value="Rainbow"
).grid(row=3, column=1, sticky="w")

var_ref_rainbow = tk.BooleanVar(value=False)
tk.Checkbutton(
    frame_top,
    text="Include an N->C Sequence Rainbow Reference Model",
    variable=var_ref_rainbow,
    font=("Arial", 9, "italic"),
).grid(row=4, column=0, columnspan=2, sticky="w", pady=(0, 15))

tk.Label(
    frame_top,
    text="2. Tag incoming files with Chain & Offset:",
    font=("Arial", 10, "bold"),
).grid(row=5, column=0, sticky="w", columnspan=2)
frame_tags = tk.Frame(frame_top)
frame_tags.grid(row=6, column=0, sticky="w", pady=5)
tk.Label(frame_tags, text="Chain:").pack(side="left")
entry_chain = tk.Entry(frame_tags, width=5)
entry_chain.insert(0, "A")
entry_chain.pack(side="left", padx=(5, 15))
tk.Label(frame_tags, text="PDB Start Residue:").pack(side="left")
entry_offset = tk.Entry(frame_tags, width=5)
entry_offset.insert(0, "1")
entry_offset.pack(side="left", padx=(5, 15))
tk.Button(
    frame_tags,
    text="+ Add Files",
    bg="#e0e0e0",
    font=("Arial", 10, "bold"),
    command=add_files,
).pack(side="left")

tk.Label(root, text="3. Queued HDX Files:", font=("Arial", 10, "bold")).pack(anchor="w")
listbox_files = tk.Listbox(root, selectmode=tk.MULTIPLE, height=6, width=70)
listbox_files.pack(fill="x", pady=(5, 5))
tk.Button(root, text="Clear List", command=clear_files).pack(anchor="e", pady=(0, 15))

tk.Button(
    root,
    text="Generate ChimeraX Matrix & Launch",
    bg="#4CAF50",
    fg="black",
    font=("Arial", 14, "bold"),
    command=generate_script,
).pack(fill="x")

root.mainloop()
