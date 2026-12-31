"""Independent bounded exact-demand GRA/WGRA/GMRA; no model, network or storage."""
from __future__ import annotations
import json
from hashlib import sha256
from heapq import heappop, heappush
from dataclasses import dataclass
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field

Version = Literal["assignment-v1"]
Model = Literal["GRA","WGRA","GMRA"]
Count = Annotated[int, Field(strict=True, ge=0, le=50)]
Q = Annotated[int, Field(strict=True, ge=0, le=10000)]
Weight = Annotated[int, Field(strict=True, ge=1, le=10000)]
SOURCE = "https://github.com/haibinnipissing/E-CARGO-Codes"

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")

class Draft(Strict):
    schema_version: Version
    data_basis: Literal["fictional_test","real_or_uncertain"] = "real_or_uncertain"
    agents: Annotated[int, Field(strict=True,ge=1,le=50)] | None = None
    roles: Annotated[int, Field(strict=True,ge=1,le=20)] | None = None
    agent_role_caps: Annotated[list[Count],Field(max_length=50)] | None = None
    exact_role_demands: Annotated[list[Count],Field(max_length=20)] | None = None
    objective: Literal["maximize_total_qualification","maximize_weighted_qualification","other"] | None = None
    q_units: Annotated[list[Annotated[list[Q|None],Field(max_length=20)]],Field(max_length=50)] | None = None
    role_weights: Annotated[list[Weight],Field(max_length=20)] | None = None
    other_constraints: Literal["explicitly_none","present","unknown"] = "unknown"
    domain: Literal["civilian_business_assignment","other_or_uncertain"] = "other_or_uncertain"

class Assessment(Strict):
    schema_version: Version = "assignment-v1"
    status: Literal["needs_information","unsupported","invalid","infeasible_count","ready_for_confirmation"]
    candidate: Model | None = None
    questions: list[str]
    input_digest: str | None = None
    source_url: str = SOURCE
    source_doi: str = "10.1109/TSMC.2022.3199096"
    limits: str = "50 agents, 20 roles, 100 assignments; exact demands and binary pairs."
    note: str = "Engineering subset only; other variants are research-only. No input values inferred."

class Confirmation(Strict):
    input_digest: Annotated[str,Field(pattern="^[a-f0-9]{64}$")]
    user_confirmed: Annotated[bool,Field(strict=True)]

class Pair(Strict):
    agent_index: int
    role_index: int

class Solution(Strict):
    schema_version: Version = "assignment-v1"
    status: Literal["optimal","infeasible","not_ready","confirmation_required"]
    candidate: Model | None
    assignments: list[Pair] = Field(default_factory=list)
    qualification_sum_units: int | None = None
    weighted_sum_units: int | None = None
    scale: int = 10000
    role_counts: list[int] = Field(default_factory=list)
    agent_counts: list[int] = Field(default_factory=list)
    input_digest: str | None = None
    verified_feasible: bool = False
    questions: list[str] = Field(default_factory=list)
    solver: str = "bounded-integer-min-cost-flow-v1"

def digest(d):
    return sha256(json.dumps(d.model_dump(mode="json"),sort_keys=True,separators=(",",":")).encode()).hexdigest()

def assess(d: Draft) -> Assessment:
    if d.data_basis != "fictional_test":
        return Assessment(status="unsupported",questions=["This owner pilot accepts fictional test data only. Use a fictional example after confirming it contains no real business records."])
    if d.domain != "civilian_business_assignment":
        return Assessment(status="unsupported",questions=["Is this a civilian business role assignment?"])
    if d.other_constraints=="present" or d.objective=="other":
        return Assessment(status="unsupported",questions=["Additional constraints or objectives require another model. Discover relevant literature; do not simplify them away."])
    bad, missing = [], []
    if d.agents is None: missing.append("How many agents are considered?")
    if d.roles is None: missing.append("How many distinct roles/tasks? A resource is not automatically a role.")
    if d.agent_role_caps is None: missing.append("What maximum number of distinct roles may each agent hold?")
    elif d.agents is not None and len(d.agent_role_caps)!=d.agents: bad.append("Specify one capacity per agent in confirmed order.")
    if d.exact_role_demands is None: missing.append("What exact number of agents must fill each role? Min/max-only demands are unsupported.")
    elif d.roles is not None and len(d.exact_role_demands)!=d.roles: bad.append("Specify one exact demand per role in confirmed order.")
    if d.other_constraints=="unknown": missing.append("Any other constraints: eligibility, time, conflict, dependencies, budget or workload? Explicitly confirm none.")
    if d.objective is None: missing.append("Maximize total qualification, or explicitly weight roles by relative importance?")
    if d.q_units is None: missing.append("Supply each agent-role qualification using the agreed normalized 0-1 scale in integer units 0-10000. Do not invent scores.")
    else:
        if d.agents is not None and len(d.q_units)!=d.agents: bad.append("Qualification matrix row count must equal agent count.")
        if d.roles is not None and any(len(r)!=d.roles for r in d.q_units): bad.append("Qualification matrix column count must equal role count.")
        if any(q is None for r in d.q_units for q in r): missing.append("Complete unknown qualifications; unknown is not zero.")
    candidate=None
    if d.agent_role_caps is not None and d.objective is not None:
        multi=any(c>1 for c in d.agent_role_caps)
        if multi and d.objective=="maximize_weighted_qualification":
            return Assessment(status="unsupported",questions=["Weighted multi-role assignment is outside the reviewed v1 subset."])
        candidate="GMRA" if multi else ("WGRA" if d.objective=="maximize_weighted_qualification" else "GRA")
    if d.objective=="maximize_weighted_qualification":
        if d.role_weights is None: missing.append("Specify one positive integer relative weight per role.")
        elif d.roles is not None and len(d.role_weights)!=d.roles: bad.append("Weight count must equal role count.")
    elif d.role_weights is not None and d.objective is not None: bad.append("Role weights apply only to weighted objective.")
    if d.roles is not None and d.agent_role_caps is not None and any(c>d.roles for c in d.agent_role_caps): bad.append("Capacity cannot exceed distinct role count.")
    if bad: return Assessment(status="invalid",candidate=candidate,questions=bad)
    if missing: return Assessment(status="needs_information",candidate=candidate,questions=missing)
    total=sum(d.exact_role_demands)
    if total>100: return Assessment(status="unsupported",candidate=candidate,questions=["Exact demand exceeds 100-assignment v1 limit."])
    if total>sum(d.agent_role_caps) or any(x>sum(c>0 for c in d.agent_role_caps) for x in d.exact_role_demands):
        return Assessment(status="infeasible_count",candidate=candidate,questions=["Demand exceeds available capacity; review requirements without silently weakening them."])
    return Assessment(status="ready_for_confirmation",candidate=candidate,questions=["Review ordered agents, roles, demands, capacities, matrix and objectives; get explicit user confirmation before solving these exact inputs."],input_digest=digest(d))

@dataclass
class Edge:
    end:int
    back:int
    capacity:int
    cost:int

def _flow(d):
    n,m=d.agents,d.roles
    caps,demands,q=d.agent_role_caps,d.exact_role_demands,d.q_units
    weight=d.role_weights or [1]*m
    end=n+m+1
    graph=[[] for _ in range(end+1)]
    def edge(a,b,cap,cost):
        direct=Edge(b,len(graph[b]),cap,cost)
        reverse=Edge(a,len(graph[a]),0,-cost)
        graph[a].append(direct); graph[b].append(reverse)
        return direct
    for i,c in enumerate(caps): edge(0,i+1,c,0)
    top=max(q[i][j]*weight[j] for i in range(n) for j in range(m))
    links={(i,j):edge(i+1,n+j+1,1,top-q[i][j]*weight[j]) for i in range(n) for j in range(m)}
    for j,x in enumerate(demands): edge(n+j+1,end,x,0)
    pot=[0]*(end+1)
    for _ in range(sum(demands)):
        dist=[None]*(end+1); prev=[None]*(end+1)
        dist[0]=0; pending=[(0,0)]
        while pending:
            value,a=heappop(pending)
            if value!=dist[a]: continue
            for k,e in enumerate(graph[a]):
                if not e.capacity: continue
                nd=value+e.cost+pot[a]-pot[e.end]
                if dist[e.end] is None or nd<dist[e.end]:
                    dist[e.end]=nd; prev[e.end]=(a,k); heappush(pending,(nd,e.end))
        if dist[end] is None: return None
        for i,v in enumerate(dist):
            if v is not None: pot[i]+=v
        a=end
        while a:
            u,k=prev[a]; e=graph[u][k]
            e.capacity-=1; graph[a][e.back].capacity+=1; a=u
    return [Pair(agent_index=i,role_index=j) for (i,j),e in links.items() if e.capacity==0]

def solve(d:Draft, confirmation:Confirmation)->Solution:
    a=assess(d)
    if a.status!="ready_for_confirmation":
        return Solution(status="infeasible" if a.status=="infeasible_count" else "not_ready",candidate=a.candidate,questions=a.questions)
    if confirmation.user_confirmed is not True or confirmation.input_digest!=a.input_digest:
        return Solution(status="confirmation_required",candidate=a.candidate,questions=["Obtain explicit user confirmation for the exact current digest; changed inputs need fresh confirmation."])
    pairs=_flow(d)
    if pairs is None:
        return Solution(status="infeasible",candidate=a.candidate,input_digest=a.input_digest,questions=["No assignment satisfies all exact demands and capacities."])
    # Independently check extracted output against supplied data, not residual edges.
    ac=[0]*d.agents; rc=[0]*d.roles; qs=ws=0; seen=set()
    for p in pairs:
        i,j=p.agent_index,p.role_index
        if (i,j) in seen or not 0<=i<d.agents or not 0<=j<d.roles: raise RuntimeError("Internal verification failure")
        seen.add((i,j)); ac[i]+=1; rc[j]+=1
        qs+=d.q_units[i][j]; ws+=d.q_units[i][j]*(d.role_weights[j] if d.role_weights else 1)
    if rc!=d.exact_role_demands or any(c>cap for c,cap in zip(ac,d.agent_role_caps)): raise RuntimeError("Internal verification failure")
    return Solution(status="optimal",candidate=a.candidate,assignments=pairs,qualification_sum_units=qs,weighted_sum_units=ws if d.role_weights else None,role_counts=rc,agent_counts=ac,input_digest=a.input_digest,verified_feasible=True)
