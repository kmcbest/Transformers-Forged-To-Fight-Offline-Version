// Authentic 6-pass separable Gaussian & Box blur for EB.Rendering.EBBlur (Hidden/EB/Blur).
// Restores UI background frosted blur (EBUIScreenCapture 4x Tap9) and post-FX blur.
Shader "Hidden/EB/Blur"
{
	Properties
	{
		_MainTex ("Texture", 2D) = "white" {}
		_BlurOffset ("Blur Offset", Vector) = (0, 1.3846154, 3.2307692, 0)
		_BlurWeight ("Blur Weight", Vector) = (0.22702703, 0.31621623, 0.07027027, 0)
		_StepSize ("Step Size", Vector) = (0.001, 0, 0, 0)
		_Ramp ("Ramp", Float) = 1
	}
	SubShader
	{
		Cull Off ZWrite Off ZTest Always
CGINCLUDE
#include "UnityCG.cginc"
sampler2D _MainTex;
float4 _BlurOffset;
float4 _BlurWeight;
float4 _StepSize;
float _Ramp;

struct v2f {
	float4 pos : SV_POSITION;
	float2 uv : TEXCOORD0;
};

v2f vert(appdata_img v)
{
	v2f o;
	o.pos = UnityObjectToClipPos(v.vertex);
	o.uv = v.texcoord;
	return o;
}

// Slight 1.45x step boost matches original 720p blur feel on modern 1080p/1440p screens.
fixed4 BlurTap5(float2 uv)
{
	float2 s = _StepSize.xy * 1.45;
	fixed4 c = tex2D(_MainTex, uv) * _BlurWeight.x;
	c += (tex2D(_MainTex, uv + s * _BlurOffset.y) + tex2D(_MainTex, uv - s * _BlurOffset.y)) * _BlurWeight.y;
	return c;
}

fixed4 BlurTap9(float2 uv)
{
	float2 s = _StepSize.xy * 1.45;
	fixed4 c = tex2D(_MainTex, uv) * _BlurWeight.x;
	c += (tex2D(_MainTex, uv + s * _BlurOffset.y) + tex2D(_MainTex, uv - s * _BlurOffset.y)) * _BlurWeight.y;
	c += (tex2D(_MainTex, uv + s * _BlurOffset.z) + tex2D(_MainTex, uv - s * _BlurOffset.z)) * _BlurWeight.z;
	return c;
}

fixed4 BlurBox(float2 uv)
{
	float2 s = _StepSize.xy * 1.25;
	fixed4 c = tex2D(_MainTex, uv + float2(-s.x, -s.y));
	c += tex2D(_MainTex, uv + float2( s.x, -s.y));
	c += tex2D(_MainTex, uv + float2(-s.x,  s.y));
	c += tex2D(_MainTex, uv + float2( s.x,  s.y));
	return c * 0.25;
}
ENDCG
		// Pass 0: GaussianTap3 / GaussianTap5
		Pass
		{
			CGPROGRAM
			#pragma vertex vert
			#pragma fragment frag0
			#pragma target 2.0
			fixed4 frag0(v2f i) : SV_Target { return BlurTap5(i.uv); }
			ENDCG
		}
		// Pass 1: GaussianTap3Ramp / GaussianTap5Ramp
		Pass
		{
			CGPROGRAM
			#pragma vertex vert
			#pragma fragment frag1
			#pragma target 2.0
			fixed4 frag1(v2f i) : SV_Target { return BlurTap5(i.uv) * _Ramp; }
			ENDCG
		}
		// Pass 2: GaussianTap7 / GaussianTap9
		Pass
		{
			CGPROGRAM
			#pragma vertex vert
			#pragma fragment frag2
			#pragma target 2.0
			fixed4 frag2(v2f i) : SV_Target { return BlurTap9(i.uv); }
			ENDCG
		}
		// Pass 3: GaussianTap7Ramp / GaussianTap9Ramp
		Pass
		{
			CGPROGRAM
			#pragma vertex vert
			#pragma fragment frag3
			#pragma target 2.0
			fixed4 frag3(v2f i) : SV_Target { return BlurTap9(i.uv) * _Ramp; }
			ENDCG
		}
		// Pass 4: Box
		Pass
		{
			CGPROGRAM
			#pragma vertex vert
			#pragma fragment frag4
			#pragma target 2.0
			fixed4 frag4(v2f i) : SV_Target { return BlurBox(i.uv); }
			ENDCG
		}
		// Pass 5: AlphaBox
		Pass
		{
			CGPROGRAM
			#pragma vertex vert
			#pragma fragment frag5
			#pragma target 2.0
			fixed4 frag5(v2f i) : SV_Target { return BlurBox(i.uv); }
			ENDCG
		}
	}
}
