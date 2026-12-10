using UnityEngine;

public enum DevastatorPoseMode {
    RobotIdle,
    CombineProcess
}

public class DevastatorStageController : MonoBehaviour {
    public DevastatorPoseMode mode = DevastatorPoseMode.RobotIdle;
    public float combineProgress = 100.0f;
    public float posX = 0.0f;
    public float posY = 0.0f;
    public float posZ = 25.0f;
    public float scale = 500.0f;
    public float rotY = 180.0f;

    public void SampleCurrentPose() {}
    public void ApplyTransform() {
        transform.localPosition = new Vector3(posX, posY, posZ);
        transform.localRotation = Quaternion.Euler(0.0f, rotY, 0.0f);
        transform.localScale = new Vector3(scale, scale, scale);
    }
    public void SetCameraCombat() {}
    public void SetCameraColossus() {}
}
