# Fresh-run acceptance checklist

- [ ] R7BuildGeometry creates a new document without editing another open model.
- [ ] Browser contains Base, ShoulderYaw, ShoulderPitch, UpperArm, Elbow, Forearm, WristPitch, Tool.
- [ ] Tool contains R7_Finger_7mm_Final_Upper and R7_Finger_7mm_Final_Lower.
- [ ] R7KinematicProof first run reports 7/7 and BENT; arm visibly bends.
- [ ] R7KinematicProof second run reports 7/7 and HOME; arm visibly returns home.
- [ ] Save native `.f3d`.
- [ ] Export `.step`.
- [ ] Do not use old R7Finalise, R7ArmFinal7mm, R7CleanArm, R7AddJoints, R7JointDoctor, or old pose scripts.
