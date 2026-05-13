"""
============================================================================
PyMOL HDX MATRIX GENERATOR (BIOCEV)
============================================================================
Description:
A GUI tool to automate the mapping of Hydrogen-Deuterium Exchange (HDX)
time-course data onto 3D protein structures in PyMOL.

Key Features:
- B-Factor Swap: Safely backs up original temperature data to 'p.real_b'
  before injecting HDX data into the active 'b' column for perfect rendering.
- Reference Model: Automatically spawns an untouched structure colored by
  original B-factors for side-by-side comparison.
- Dynamic Recoloring: Injects a custom 'apply_hdx' command into PyMOL so
  users can easily restore the HDX heatmap after altering colors.
============================================================================
"""

import tkinter as tk
from tkinter import filedialog, messagebox
import os
import platform
import subprocess
import re

# Global memory to store queued files and their metadata
file_records = []


def browse_pdb():
    """Opens file dialog for the user to select the master structure."""
    filename = filedialog.askopenfilename(
        title="Select Protein Structure",
        filetypes=[("PDB Files", "*.pdb *.cif"), ("All Files", "*.*")],
    )
    if filename:
        entry_pdb.delete(0, tk.END)
        entry_pdb.insert(0, filename)


def parse_filename(filename):
    """
    Extracts time (seconds) and condition (group) from the filename.
    Expected format: name_time_condition.txt (e.g., Protein_60_2.txt)
    """
    base = os.path.basename(filename)
    match = re.search(r"_(\d+)_(\d+)\.(txt|csv)$", base)
    if match:
        return match.group(1), match.group(2)

    # Fallback if standard format is missing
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
    """Core Engine: Parses data, scales colors, and writes the .pml script."""
    pdb_input = entry_pdb.get().strip()
    if not pdb_input or not file_records:
        messagebox.showerror("Error", "Please select a PDB file and add HDX data.")
        return

    # Smart Routing: Save outputs next to the PDB file
    output_dir = os.path.dirname(pdb_input)
    if not output_dir:
        output_dir = os.path.dirname(file_records[0]["path"])
    pdb_base_name = os.path.splitext(os.path.basename(pdb_input))[0]

    # --- 1. AUTO-SCALE LOGIC ---
    # Find absolute minimum and maximum HDX values across all files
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

    # Force a perfectly symmetrical zero-centered color scale
    if global_min == float("inf"):
        calc_min, calc_max = -10, 10
    elif global_min < 0:
        max_abs = max(abs(global_min), abs(global_max))
        calc_min, calc_max = -max_abs, max_abs
    else:
        calc_min, calc_max = global_min, global_max

    # --- 2. MATRIX SORTING ---
    unique_times = set(r["time"] for r in file_records)
    unique_conds = set(r["condition"] for r in file_records)
    sort_key = lambda x: int(x) if str(x).isdigit() else float("inf")
    sorted_times = sorted(list(unique_times), key=sort_key)
    sorted_conds = sorted(list(unique_conds), key=sort_key)

    # --- 3. BUILD THE PYMOL SCRIPT (.PML) ---
    pdb_input_fwd = pdb_input.replace("\\", "/")
    pml_lines = [
        "# --- DYNAMIC HDX MATRIX FOR PYMOL ---",
        "reinitialize",
        f'load "{pdb_input_fwd}", master_model',
        "hide everything, all",
        "show cartoon, all",
        "bg_color white",
        "set grid_mode, 1",  # Enable native Tiling
    ]

    model_names = []
    slot_counter = 1

    # Spawn Original B-Factor Reference Model (if requested)
    if var_ref_bfactor.get():
        pml_lines.append("\ncreate Reference_B_Factors, master_model")
        pml_lines.append(f"set grid_slot, {slot_counter}, Reference_B_Factors")
        model_names.append("Reference_B_Factors")
        slot_counter += 1

    # Spawn HDX Matrix Models
    for i, cond in enumerate(sorted_conds):
        for j, t in enumerate(sorted_times):
            model_name = f"Cond{cond}_{t}s"
            model_names.append(model_name)
            pml_lines.append(f"\ncreate {model_name}, master_model")
            pml_lines.append(f"set grid_slot, {slot_counter}, {model_name}")
            slot_counter += 1

    pml_lines.append("\ndelete master_model")

    # --- 4. THE B-FACTOR SWAP (BULLETPROOF DATA INJECTION) ---
    pml_lines.append("\n# Backup original B-factors and set a 'missing data' flag")
    pml_lines.append("alter all, p.real_b = b")
    pml_lines.append("alter all, b = -9999.0")

    if var_ref_bfactor.get():
        pml_lines.append("\n# Restore original B-factors for the Reference Model ONLY")
        pml_lines.append("alter Reference_B_Factors, b = p.real_b")

    pml_lines.append("\n# Injecting HDX Data")
    for record in file_records:
        model_name = f"Cond{record['condition']}_{record['time']}s"
        chain = record["chain"]
        offset = record["offset"]

        try:
            with open(record["path"], mode="r") as file:
                for line in file:
                    parts = line.split()
                    if len(parts) >= 2:
                        pdb_res_num = int(parts[0]) + offset - 1
                        val = float(parts[1])
                        pml_lines.append(
                            f"alter {model_name} and chain {chain} and resi {pdb_res_num}, b={val}"
                        )
        except Exception as e:
            messagebox.showerror("File Error", f"Could not read {record['path']}: {e}")
            return

    pml_lines.append("\nsort")

    # --- 5. INITIAL COLORING ---
    pml_lines.append("\n# Applying Colors")
    if var_ref_bfactor.get():
        pml_lines.append("spectrum b, rainbow, Reference_B_Factors")

    for model_name in model_names:
        if model_name == "Reference_B_Factors":
            continue
        # Color missing data black
        pml_lines.append(f"color black, {model_name} and b < -9990.0")
        # Apply Heatmap to valid HDX data
        pml_lines.append(
            f"spectrum b, blue_white_red, {model_name} and b > -9990.0, minimum={calc_min}, maximum={calc_max}"
        )

    pml_lines.append("zoom all")

    # --- 6. INJECT CUSTOM PYTHON COMMAND FOR DYNAMIC RE-COLORING ---
    pml_lines.append("\n# --- CUSTOM RESTORE COMMAND ---")
    pml_lines.append("python")
    pml_lines.append("def apply_hdx(selection='all'):")
    pml_lines.append("    print('Applying HDX palette to: ' + str(selection))")
    if var_ref_bfactor.get():
        pml_lines.append(
            "    cmd.spectrum('b', 'rainbow', '(' + str(selection) + ') and Reference_B_Factors')"
        )
    pml_lines.append(
        "    cmd.color('black', '(' + str(selection) + ') and not Reference_B_Factors and b < -9990.0')"
    )
    pml_lines.append(
        f"    cmd.spectrum('b', 'blue_white_red', '(' + str(selection) + ') and not Reference_B_Factors and b > -9990.0', minimum={calc_min}, maximum={calc_max})"
    )
    pml_lines.append("cmd.extend('apply_hdx', apply_hdx)")
    pml_lines.append("python end")

    pml_lines.extend(
        [
            "\nprint ''",
            "print '====================================================='",
            "print ' HDX DATA SUCCESSFULLY LOADED!'",
            "print ' To restore HDX colors at any time, use the command:'",
            "print '   apply_hdx [selection]'",
            "print ''",
            "print ' Examples:'",
            "print '   apply_hdx                  (Colors everything)'",
            "print '   apply_hdx chain A          (Colors only chain A)'",
            "print '   apply_hdx sele             (Colors current selection)'",
            "print '====================================================='",
            "print ''",
        ]
    )

    # --- 7. SAVE AND LAUNCH ---
    output_filename_pml = os.path.join(output_dir, f"{pdb_base_name}_pymol_matrix.pml")
    output_filename_txt = os.path.join(
        output_dir, f"{pdb_base_name}_pymol_commands.txt"
    )

    with open(output_filename_pml, "w") as f:
        f.write("\n".join(pml_lines))
    with open(output_filename_txt, "w") as f:
        f.write("\n".join(pml_lines))

    try:
        if platform.system() == "Darwin":
            subprocess.run(["open", "-a", "PyMOL", output_filename_pml])
        elif platform.system() == "Windows":
            os.startfile(output_filename_pml)
        else:
            subprocess.run(["pymol", output_filename_pml])
    except Exception as e:
        messagebox.showwarning("Launch Error", f"Error launching PyMOL: \n{e}")


# ==========================================
# BUILD THE GUI WINDOW
# ==========================================
root = tk.Tk()
root.title("PyMOL HDX Matrix Generator")
root.geometry("600x520")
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

var_ref_bfactor = tk.BooleanVar(value=False)
tk.Checkbutton(
    frame_top,
    text="Include Original B-Factor Reference Model",
    variable=var_ref_bfactor,
    font=("Arial", 9, "italic"),
).grid(row=2, column=0, columnspan=2, sticky="w", pady=(0, 15))

tk.Label(
    frame_top,
    text="2. Tag incoming files with Chain & Offset:",
    font=("Arial", 10, "bold"),
).grid(row=3, column=0, sticky="w", columnspan=2)
frame_tags = tk.Frame(frame_top)
frame_tags.grid(row=4, column=0, sticky="w", pady=5)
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
    text="Generate PyMOL Script & Launch",
    bg="#4CAF50",
    fg="black",
    font=("Arial", 14, "bold"),
    command=generate_script,
).pack(fill="x")

root.mainloop()
