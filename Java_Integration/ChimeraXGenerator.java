package Java_Integration;

import java.io.File;
import java.io.FileWriter;
import java.io.IOException;
import java.awt.Desktop;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * ============================================================================
 * CHIMERAX AUTOMATION ENGINE (2D MATRIX IMPLEMENTATION)
 * ============================================================================
 * Purpose:
 * This class acts as the backend engine for generating Hydrogen-Deuterium
 * Exchange (HDX) heatmaps in UCSF ChimeraX. It processes grouped HDX data,
 * automatically scales color palettes for cross-comparison, generates a 2D
 * visual matrix (Conditions = Rows, Times = Columns), and writes lightning-fast
 * data loading scripts (.defattr and .cxc).
 * * Instructions for Developers:
 * Drop this class into your project's src/ directory (and update the package).
 * Call the main public method `generateAndLaunchMatrix()` passing the target
 * PDB file, the grouped data records, and your boolean preferences.
 * ============================================================================
 */
public class ChimeraXGenerator {

    /**
     * Represents a single amino acid's HDX value.
     */
    public static class HDXDataPoint {
        public String chain;
        public int residueNum;
        public double value;

        public HDXDataPoint(String chain, int residueNum, double value) {
            this.chain = chain;
            this.residueNum = residueNum;
            this.value = value;
        }
    }

    /**
     * Represents a complete dataset for a specific Time and Condition.
     * Contains a list of all amino acid data points belonging to this state.
     */
    public static class HDXRecord {
        public String condition; // e.g., "1", "WT", "Mutant"
        public String time; // e.g., "20", "60"
        public List<HDXDataPoint> dataPoints;

        public HDXRecord(String condition, String time, List<HDXDataPoint> dataPoints) {
            this.condition = condition;
            this.time = time;
            this.dataPoints = dataPoints;
        }
    }

    /**
     * Core generation engine. Builds the required ChimeraX files and executes them.
     * * @param pdbFilePath Absolute or relative path to the local PDB/CIF file.
     * 
     * @param records        List of HDXRecords containing the parsed data.
     * @param includeRainbow If true, generates an extra N->C rainbow colored
     *                       reference model.
     */
    public static void generateAndLaunchMatrix(String pdbFilePath, List<HDXRecord> records, boolean includeRainbow) {

        if (records == null || records.isEmpty()) {
            System.err.println("Error: No HDX records provided to the ChimeraX Generator.");
            return;
        }

        // --- 1. SMART ROUTING ---
        // Determines the output directory based on where the PDB file lives
        File pdbFile = new File(pdbFilePath);
        String outputDir = pdbFile.getParent();
        if (outputDir == null) {
            outputDir = "."; // Fallback to current working directory
        }

        String pdbName = pdbFile.getName();
        int dotIndex = pdbName.lastIndexOf('.');
        String baseName = (dotIndex == -1) ? pdbName : pdbName.substring(0, dotIndex);

        // --- 2. AUTO-SCALE LOGIC ---
        // Scan all data across all conditions/times to find absolute min and max
        double globalMin = Double.MAX_VALUE;
        double globalMax = -Double.MAX_VALUE;

        for (HDXRecord record : records) {
            for (HDXDataPoint dp : record.dataPoints) {
                if (dp.value < globalMin)
                    globalMin = dp.value;
                if (dp.value > globalMax)
                    globalMax = dp.value;
            }
        }

        // Calculate perfectly symmetrical bounds so 0.0 always maps to pure white
        double calcMin = -10.0;
        double calcMax = 10.0;

        if (globalMin != Double.MAX_VALUE) {
            if (globalMin < 0) {
                double maxAbs = Math.max(Math.abs(globalMin), Math.abs(globalMax));
                calcMin = -maxAbs;
                calcMax = maxAbs;
            } else {
                calcMin = globalMin;
                calcMax = globalMax;
            }
        }

        // --- 3. MATRIX SORTING LOGIC ---
        // Extract unique conditions and times to build the 2D grid structure
        Set<String> uniqueTimes = new HashSet<>();
        Set<String> uniqueConds = new HashSet<>();
        for (HDXRecord r : records) {
            uniqueTimes.add(r.time);
            uniqueConds.add(r.condition);
        }

        // Custom comparator to sort naturally (e.g., 20s before 60s, rather than
        // alphabetically)
        Comparator<String> naturalSort = (s1, s2) -> {
            try {
                return Integer.compare(Integer.parseInt(s1), Integer.parseInt(s2));
            } catch (NumberFormatException e) {
                return s1.compareTo(s2); // Fallback to string sort if it's text like "WT"
            }
        };

        List<String> sortedTimes = new ArrayList<>(uniqueTimes);
        List<String> sortedConds = new ArrayList<>(uniqueConds);
        sortedTimes.sort(naturalSort);
        sortedConds.sort(naturalSort);

        // --- 4. BUILD THE CHIMERAX SCRIPT (.CXC) ---
        StringBuilder cxc = new StringBuilder();
        cxc.append("# --- DYNAMIC HDX MATRIX VISUALIZATION ---\n");
        cxc.append("close all\n");

        // Use forward slashes for cross-platform ChimeraX compatibility
        cxc.append("open \"").append(pdbFilePath.replace("\\", "/")).append("\"\n");

        int currentModelId = 2; // Model #1 is the hidden master structure
        List<String> orderedMids = new ArrayList<>();
        Map<String, String> modelMap = new HashMap<>(); // Maps "Time_Condition" to Model ID

        // Optional: Spawn the N->C Sequence Reference Model
        if (includeRainbow) {
            String refMid = String.valueOf(currentModelId);
            orderedMids.add(refMid);
            cxc.append("combine #1 name Reference_N_to_C modelId #").append(refMid).append("\n");
            cxc.append("color rainbow #").append(refMid).append("\n");
            currentModelId++;
        }

        // Clone the master model for every cell in the 2D grid
        for (String cond : sortedConds) {
            for (String t : sortedTimes) {
                String midStr = String.valueOf(currentModelId);
                String mapKey = t + "_" + cond; // Unique composite key
                modelMap.put(mapKey, midStr);
                orderedMids.add(midStr);

                cxc.append("combine #1 name Cond").append(cond).append("_").append(t).append("s modelId #")
                        .append(midStr).append("\n");
                currentModelId++;
            }
        }

        cxc.append("close #1\nhide atoms\nshow cartoons\n");

        // --- 5. BUILD THE ATTRIBUTE FILE (.DEFATTR) ---
        // This bypasses the ChimeraX command line bottleneck for instant array loading
        StringBuilder defattr = new StringBuilder();
        defattr.append("attribute: hd_exchange\n");
        defattr.append("match mode: 1-to-1\n");
        defattr.append("recipient: residues\n");

        for (HDXRecord record : records) {
            String mapKey = record.time + "_" + record.condition;
            String midStr = modelMap.get(mapKey);

            if (midStr != null) {
                for (HDXDataPoint dp : record.dataPoints) {
                    // Format: <tab> #ModelId/Chain:Residue <tab> Value
                    defattr.append(String.format("\t#%s/%s:%d\t%.4f\n", midStr, dp.chain, dp.residueNum, dp.value));
                }
            }
        }

        // Save the .defattr file
        File defattrFile = new File(outputDir, baseName + "_hdx.defattr");
        try (FileWriter writer = new FileWriter(defattrFile)) {
            writer.write(defattr.toString());
        } catch (IOException e) {
            System.err.println("Error writing .defattr file: " + e.getMessage());
            return;
        }

        // --- 6. APPLY COLORS ---
        cxc.append("\n# --- LOAD ATTRIBUTES AND COLOR ---\n");
        cxc.append("open \"").append(defattrFile.getAbsolutePath().replace("\\", "/")).append("\"\n");

        // We only apply the Blue-White-Red HDX palette to the data models (skipping the
        // rainbow reference)
        for (String midStr : orderedMids) {
            if (includeRainbow && midStr.equals("2")) {
                continue; // Skip coloring the reference model
            }
            cxc.append("color #").append(midStr).append(" black\n"); // Missing data becomes black
            cxc.append(String.format(
                    "color byattribute hd_exchange #%s palette blue:white:red range %.2f,%.2f novalue black\n", midStr,
                    calcMin, calcMax));
        }

        // --- 7. GRID LAYOUT AND UI TILING ---
        cxc.append("\n# --- GRID LAYOUT AND UI ---\n");

        // If there is a reference model, we need 1 extra column for it to fit cleanly
        int numCols = sortedTimes.size() + (includeRainbow ? 1 : 0);
        String midsJoined = String.join(",", orderedMids);

        cxc.append("tile #").append(midsJoined).append(" columns ").append(numCols).append("\n");

        // Add Interactive UI Buttons to the 3D viewport
        cxc.append(
                String.format("alias show_key key blue:%.2f white:0.0 red:%.2f labelColor black\n", calcMin, calcMax));
        cxc.append("alias hide_key ~key\n");
        cxc.append("buttonpanel Legend add \"Show Legend\" command show_key\n");
        cxc.append("buttonpanel Legend add \"Hide Legend\" command hide_key\n");

        cxc.append("set bgColor white\nview\n");

        // --- 8. SAVE SCRIPT AND LAUNCH ---
        File cxcFile = new File(outputDir, baseName + "_matrix_timecourse.cxc");
        try {
            try (FileWriter writer = new FileWriter(cxcFile)) {
                writer.write(cxc.toString());
            }

            // Instruct the OS to launch ChimeraX with the generated script
            if (Desktop.isDesktopSupported()) {
                Desktop.getDesktop().open(cxcFile);
            } else {
                System.err.println("Desktop operations not supported. Cannot auto-launch ChimeraX.");
            }
        } catch (IOException e) {
            System.err.println("Error writing or launching .cxc script: " + e.getMessage());
        }
    }
}