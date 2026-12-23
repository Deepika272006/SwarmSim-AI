# OpenMotion demo outline (under 3 minutes)

Use https://open-design.ai/skills/openmotion/ and https://github.com/nexu-io/openmotion to install/connect the video studio. Use original screen recordings from the working SwarmSim application, not synthetic footage presented as proof. Preserve the editable project and verify its exported MP4.

* 0:00–0:15: title, problem of mission continuity under simulated faults.
* 0:15–0:35: architecture, explicitly distinguish 10 lightweight simulated drones from experimental hybrid 3 PX4 SITL + 7 lightweight agents.
* 0:35–1:00: actual UI and rule-based natural-language planning, approval.
* 1:00–1:35: lightweight mission, actual failure injection and autonomous recovery.
* 1:35–1:55: actual mapping, virtual LiDAR and network metrics.
* 1:55–2:15: actual Agentboxd verified role events and unsent operator-review draft, if live validation succeeds.
* 2:15–2:42: documented benchmark findings: 3577 newly mapped cells versus 412 for unprotected failure configuration; 90.56% of baseline mapped-cell gain. Specific controlled runs, not general performance guarantees. Healthy-drone landing verified, not all drones landing after injected failure.
* 2:42–2:58: limitations, GitHub repository, conclusion.

Replace the Agentboxd segment with more validated mission footage if the live integration is unavailable. Keep the final export under three minutes.
