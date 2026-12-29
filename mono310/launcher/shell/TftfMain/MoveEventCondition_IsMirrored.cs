using EB;
using EB.MoveEditor;

// Added for 9.2.0 move JSON compatibility (e.g. move_kickback_special_01):
// evaluates whether the MoveSequencer is running on the mirrored (P1 / right-side) fighter.
[MoveEventCondition(FriendlyName = "Is Mirrored")]
[Serializable]
public class MoveEventCondition_IsMirrored : MoveEventCondition
{
	protected override MoveEventConditionResult TestCondition(MoveSequencer target, SequencerMode mode)
	{
		return (target != null && target.Flipped) ? MoveEventConditionResult.Pass : MoveEventConditionResult.Fail;
	}
}
