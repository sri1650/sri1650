# Data sources and rights

## Industrial relevance

- Dexory, "The robotics behind Dexory's automated inventory management system": https://www.dexory.com/insights/the-robotics-behind-dexorys-automated-inventory-management-system . Public description of changing warehouse geometry and localisation. This study is independent, not an implementation of their patented or proprietary approach.
- Role: https://job-boards.greenhouse.io/dexory/jobs/5017487101 . Robot incident diagnosis, ROS/CAN, mapping and recovery documentation.

## Recorded-scan benchmark actually executed

Original recordings attributed to Dirk Haehnel (Intel Research Lab) and Cyrill Stachniss (MIT CSAIL) by StachnissLab, Pre-2014 Robotics 2D-Laser Datasets: https://www.ipb.uni-bonn.de/datasets/ .

Converted JSON source inspected and retrieved through GitHub: https://github.com/YoloPopo/SLAM-Scan-Matching . Original JSON blobs: `DataSet/intel.json` (SHA `3017aff0d227860e611cff1370e3d43d3d2488be`; 910 scan entries) and `DataSet/csail.json` (SHA `70e4652a40b1f28e9f2f221b98655bdeafefc587`; 406 entries). Both contain a `map` dictionary keyed by timestamp. The repository uses an inclusive 180-degree angle convention; use 180 beams at uniformly spaced angles from -90 to +90 degrees, every second beam retained. Scan indices are the midpoints of 12 equally sized chronological bins per dataset. Transfer uses uint16 centimetres and FNV-1a checksums; all 24 transferred scans verified, none excluded. See recorded_scan_manifest.csv for exact indices, timestamps and checksums. The downloader verifies the original Git blob SHA before selecting ranges. The private transfer payload is not distributed.

The mirror's MIT licence for its code does not automatically settle original recording rights. Acknowledge the originating authors; verify their dataset terms before redistribution or commercial use. No raw recording, raster map or personal imagery is included in the public-ready package. Result CSVs contain aggregate and derived perturbation metrics only, not original range arrays.

## TorWIC (not downloaded or evaluated)

https://github.com/Viky397/TorWICDataset ; official licence: https://github.com/Viky397/TorWICDataset/tree/main/License . The Mapping data are from an OTTO 100 warehouse robot, 18 trajectories in four scenarios. Reference poses are offline LiDAR-SLAM estimates rather than independent metrology. External Drive recording downloads were unavailable in this build environment. Non-commercial and attribution restrictions apply; confirm permitted use before a job portfolio or onward sharing. Do not include it in repository.

## LILocBench (optional, real bag adapter supplied but unexecuted)

Trekel et al., "Benchmark for Evaluating Long-Term Localization in Indoor Environments Under Substantial Static and Dynamic Scene Changes", IROS 2025. https://www.ipb.uni-bonn.de/html/projects/localization_benchmark/ . Recorded Clearpath Dingo indoor office environment, two LiDARs, wheel odometry and ceiling-AprilTag pose references. Official map created using separate mapping sequence; dynamics_0 includes moving people. Direct archive and GT links are documented in `prepare_bonn.py`. Data terms should be verified for intended reuse; retain data in private_data, not in GitHub. Adapter expects a ROS1 no-camera bag, TUM-format reference, and ROS map YAML/PGM archive. Static TF is resolved from the bag, or explicitly calibrated transform must be supplied. AnyReader ingestion has not been tested here; optional dependencies and helpers are provided. No results from this benchmark are claimed yet.
