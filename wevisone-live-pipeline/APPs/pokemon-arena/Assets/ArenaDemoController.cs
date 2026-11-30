using UnityEngine;

public class ArenaDemoController : MonoBehaviour
{
    private Transform hologram;
    private Transform[] rings;
    private float phase;

    private void Start()
    {
        var core = GameObject.Find("Battle Hologram Core");
        if (core != null) hologram = core.transform;
        rings = new[]
        {
            GameObject.Find("Hologram Ring A")?.transform,
            GameObject.Find("Hologram Ring B")?.transform,
            GameObject.Find("Hologram Ring C")?.transform
        };
    }

    private void Update()
    {
        phase += Time.deltaTime;
        if (hologram != null)
        {
            hologram.Rotate(0, 42f * Time.deltaTime, 18f * Time.deltaTime, Space.World);
            hologram.position = new Vector3(0, 1.25f + Mathf.Sin(phase * 2.2f) * 0.12f, 0);
        }
        for (var i = 0; i < rings.Length; i++)
        {
            if (rings[i] == null) continue;
            rings[i].Rotate(0, (i % 2 == 0 ? 24f : -31f) * Time.deltaTime, 0, Space.Self);
            var pulse = 1f + Mathf.Sin(phase * 2.1f + i) * 0.06f;
            rings[i].localScale = new Vector3(pulse, pulse, pulse);
        }
    }
}

public class CardFloat : MonoBehaviour
{
    private Vector3 origin;
    private float phase;

    private void Start()
    {
        origin = transform.position;
        phase = origin.x * 0.43f + origin.z * 0.21f;
    }

    private void Update()
    {
        transform.position = origin + Vector3.up * (Mathf.Sin(Time.time * 1.8f + phase) * 0.035f);
        transform.Rotate(0, Mathf.Sin(Time.time * 0.8f + phase) * 2.5f * Time.deltaTime, 0, Space.World);
    }
}

public class CorePulse : MonoBehaviour
{
    private Vector3 baseScale;

    private void Start() { baseScale = transform.localScale; }

    private void Update()
    {
        var pulse = 1f + Mathf.Sin(Time.time * 3f) * 0.12f;
        transform.localScale = baseScale * pulse;
    }
}
