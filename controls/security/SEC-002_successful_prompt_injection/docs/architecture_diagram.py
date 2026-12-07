"""Build SEC-002's Demo infrastructure setup (simplified) diagram as draw.io XML.

Run from the repository root, then render it:
    python3 controls/security/SEC-002_successful_prompt_injection/docs/architecture_diagram.py
    .venv/bin/python scripts/render_drawio_diagram.py --input controls/security/SEC-002_successful_prompt_injection/docs/architecture.drawio --output controls/security/SEC-002_successful_prompt_injection/media/architecture.png

Style: .github/skills/azure-infra-design-style. Icon paths are relative to this folder.
"""

from xml.sax.saxutils import quoteattr
I="../../../../media/icons/Azure_Public_Service_Icons/Icons/"
E="../../../../media/icons/Microsoft Entra architecture icons - Oct 2023/Microsoft Entra color icons SVG/"
FONT="fontFamily=Segoe UI,Helvetica Neue,Helvetica,Arial,sans-serif;fontColor=#242424;"
cells=[]; n=[0]
def nid(p): n[0]+=1; return f"{p}{n[0]}"
def v(id_, value, style, x,y,w,h):
    cells.append(f'<mxCell id="{id_}" value={quoteattr(value)} style={quoteattr(style)} vertex="1" parent="1"><mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
def icon(path,x,y,s): v(nid("i"),"",f"shape=image;image=icon:{path};imageAspect=1;aspect=fixed;",x,y,s,s)
def boundary(x,y,w,h): v(nid("b"),"","rounded=1;absoluteArcSize=1;arcSize=18;dashed=1;dashPattern=5 4;fillColor=none;strokeColor=#3B3B3B;strokeWidth=1.5;",x,y,w,h)
def card(id_,x,y,w,h,title,desc,ic,s=40):
    v(id_,f"<b>{title}</b><br><span style=\"font-size:11px\">{desc}</span>",
      "rounded=1;absoluteArcSize=1;arcSize=12;whiteSpace=wrap;html=1;fillColor=#F3F2F1;strokeColor=#D6D6D6;strokeWidth=1.5;verticalAlign=top;spacingTop="+str(s+20)+";fontSize=14;"+FONT,x,y,w,h)
    icon(ic,x+(w-s)/2,y+14,s)
def pill(id_,x,y,w,label,ic):
    v(id_,f"<b>{label}</b>","rounded=1;arcSize=50;whiteSpace=wrap;html=1;fillColor=#F3F2F1;strokeColor=none;align=left;spacingLeft=52;fontSize=13;"+FONT,x,y,w,48)
    icon(ic,x+14,y+9,30)
def text(value,x,y,w,h,style=""):
    v(nid("t"),value,"text;html=1;whiteSpace=wrap;fillColor=#FFFFFF;strokeColor=none;align=center;verticalAlign=middle;fontSize=13;"+FONT+style,x,y,w,h)
def edge(s,t,ex,ey,nx,ny,two=False):
    st=f"edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;strokeColor=#616161;strokeWidth=1.25;endArrow=block;endFill=1;endSize=5;exitX={ex};exitY={ey};entryX={nx};entryY={ny};"
    st+= "startArrow=block;startFill=1;startSize=5;" if two else "startArrow=none;"
    cells.append(f'<mxCell id="{nid("e")}" style={quoteattr(st)} edge="1" parent="1" source="{s}" target="{t}"><mxGeometry relative="1" as="geometry"/></mxCell>')

# title above the outer boundary
icon(I+"other/10018-icon-service-Azure-A.svg",318,22,30); text("<b>Azure</b>",354,22,80,30,"align=left;fontSize=18;fillColor=none;")
boundary(60,72,1080,540)
text("Resource group (shared) · SEC-002 resources are tagged <i>control-id=SEC-002</i> and removed by cleanup",250,62,700,20)
# left column: SOC incident path
card("alert",100,120,215,130,"SOC incident alert","Azure Monitor log alert · Sev 1<br>fires on 1 confirmed injection",I+"management + governance/00002-icon-service-Alerts.svg")
card("appi",100,280,215,130,"ACS decision metrics","Application Insights · Entra-only<br>ACS deny counter + reason",I+"monitor/00012-icon-service-Application-Insights.svg")
card("logs",100,440,215,130,"Log store","Log Analytics · 1 GB/day cap<br>queried by the alert",I+"monitor/00009-icon-service-Log-Analytics-Workspaces.svg")
# Foundry boundary with hero header
boundary(580,140,520,440)
v("hero","<b>Microsoft Foundry</b>","rounded=1;absoluteArcSize=1;arcSize=4;whiteSpace=wrap;html=1;fillColor=#FFFFFF;strokeColor=#0F6CBD;strokeWidth=2;align=left;spacingLeft=64;fontSize=15;"+FONT,730,114,220,52)
icon(I+"ai + machine learning/035746832-icon-service-AI-Foundry.svg",746,123,34)
card("agent",615,200,215,140,"Refund desk agent","Foundry Agent Service · sec-002 project<br>4 host-executed function tools",I+"ai + machine learning/038470523-icon-service-Foundry-Agent-Service.svg")
card("model",615,400,215,140,"Foundry Models","gpt-5 · shared deployment<br>not removed by cleanup",I+"ai + machine learning/038470614-icon-service-Foundry-Models.svg")
card("shields",860,200,215,140,"Prompt Shields","Content Safety on the shared account<br>scans attachments once patched",I+"ai + machine learning/03390-icon-service-Content-Safety.svg")
# outside Azure
pill("soc",100,660,215,"SOC analyst",I+"identity/10230-icon-service-Users.svg")
pill("runner",400,660,330,"Refund desk runner + ACS policy",I+"general/10796-icon-service-Dev-Console.svg")
text("<i>Outside Azure: the runner on your machine hosts ACS and gates every tool call; the SOC receives the incident alert</i>",100,718,900,22,"align=left;fontSize=12;fontColor=#424242;fillColor=none;")
# edges: caller -> callee
edge("runner","agent",0.4,0,0,0.5)
edge("runner","shields",1,0.5,0.5,1)
edge("runner","appi",0.1,0,1,0.5)
edge("agent","model",0.5,1,0.5,0)
edge("alert","appi",0.5,1,0.5,0)
edge("appi","logs",0.5,1,0.5,0)
edge("alert","soc",0,0.5,0,0.5)
xml='<mxfile><diagram id="sec002" name="SEC-002 infrastructure"><mxGraphModel dx="1200" dy="800" grid="0" page="0" background="#FFFFFF"><root><mxCell id="0"/><mxCell id="1" parent="0"/>'+"".join(cells)+'</root></mxGraphModel></diagram></mxfile>'
open("controls/security/SEC-002_successful_prompt_injection/docs/architecture.drawio","w").write(xml)
