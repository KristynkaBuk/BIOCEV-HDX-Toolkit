# BIOCEV-HDX Matrix Toolkits

This repository contains two distinct Python-based GUI applications designed to automate the visualization of Hydrogen-Deuterium Exchange (HDX) time-course data onto 3D protein complexes.

You can choose to render your heatmaps in either **PyMOL** or **UCSF ChimeraX**.

## 🚀 Key Features Shared by Both Tools
* **Smart Parsing:** Automatically extracts incubation times and condition groups from standard file names (e.g., `Protein_60_2.txt` -> 60s, Condition 2).
* **Matrix Layout:** Perfectly sorts and tiles your proteins into a 2D visual grid (Rows = Conditions, Columns = Time).
* **Global Auto-Scaling:** Mathematically locks your color scale across all models so that `0.0` is always pure white.
* **Complex Mapping:** Data from Chain A and Chain B uploaded for the same time/condition are seamlessly merged onto the same physical model.
* **Missing Data:** Any amino acids without data are safely isolated and colored pure black.

---

## 🛠 Which tool should I use?

### 1. The PyMOL Generator (`2_hdx_pymol_gui.py`)
Best for users heavily integrated into the PyMOL ecosystem who want to preserve original temperature data.
* **The B-Factor Swap:** To use PyMOL's native `spectrum` engine, the script safely hides your original temperature B-factors inside a custom property (`p.real_b`) before mapping the HDX data. 
* **Dynamic Recoloring (`apply_hdx`):** The script injects a custom command into your PyMOL session. If you change your protein to rainbow to inspect a domain, simply type `apply_hdx all` or `apply_hdx chain A` into the PyMOL console to instantly restore the HDX heatmap!
* **Command Dump:** Outputs a plain `.txt` file containing the raw PyMOL commands alongside the executable `.pml` script.

### 2. The ChimeraX Generator (`1_hdx_chimerax_gui.py`)
Best for massive datasets and lightning-fast loading.
* **Native Attributes:** Does not touch B-factors. It uses ChimeraX's `.defattr` array loading to assign a native `hd_exchange` property.
* **Speed:** Loads arrays in a fraction of a second, avoiding the loop iteration lag seen in PyMOL.
* **Interactive UI:** Automatically spawns clickable Legend buttons inside the 3D viewport.

---

## 📖 Usage Instructions

1. Run either python script from your terminal:
   ```bash
   python 1_hdx_chimerax_gui.py
   # OR
   python 2_hdx_pymol_gui.py

2. Select Protein Structure: Browse for your local .pdb or .cif file.

3. Tagging: Type your Target Chain (e.g., A) and the PDB Start Residue (e.g., 1).

4. Queue Files: Click + Add Files and select the .txt exports from the peptide splitter. Repeat Steps 3 and 4 to add data for other chains (e.g., Chain B).

5. Generate: Click the green execute button. The script will save the generated visualization files into the same directory as your PDB file and automatically launch the software.

📄 Input Data Format
Files should be space or tab-separated .txt exports with no headers.

Column 1: Amino acid sequence index

Column 2: HDX Value (Positive or Negative)

Example:

Plaintext
5 2.1706452
6 2.1706452
7 0.2262231