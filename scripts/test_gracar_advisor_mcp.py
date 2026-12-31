"""Independent exact GRACAR oracle, boundary and semantic checks; no real data."""
import itertools,json,random,time,hashlib
from test_solution_advisor_mcp import base
from app.evidence.solution_advisor_mcp import assess,solve,digest,Confirmation

def gracar(**kw):
    args=dict(schema_version="assignment-v2",agents=4,roles=2,agent_role_caps=[1]*4,exact_role_demands=[2,2],q_units=[[9000,1000],[8000,1000],[1000,8000],[1000,9000]],same_role_conflicts=[{"agent_a":0,"agent_b":1}])
    args.update(kw);return base(**args)

def run(d):
    return solve(d,Confirmation(input_digest=digest(d),user_confirmed=True))

def oracle(d):
    # Independent enumeration of one role or idle per agent, not role subsets/DP.
    best=None
    for assignment in itertools.product(range(-1,d.roles),repeat=d.agents):
        if any(j>=0 and not d.agent_role_caps[i] for i,j in enumerate(assignment)):continue
        if any(assignment.count(j)!=d.exact_role_demands[j] for j in range(d.roles)):continue
        if any(assignment[c.agent_a]>=0 and assignment[c.agent_a]==assignment[c.agent_b] for c in d.same_role_conflicts):continue
        value=sum(d.q_units[i][j] for i,j in enumerate(assignment) if j>=0)
        if best is None or value>best: best=value
    return best

def main():
    rng=random.Random(82619);counts={"optimal":0,"infeasible":0}
    for k in range(160):
        n=rng.randrange(4,7);m=3;caps=[rng.randrange(2) if k%3==0 else 1 for _ in range(n)]
        if k%2==0:
            target=[rng.randrange(-1,m) if c else -1 for c in caps]
            demands=[target.count(j) for j in range(m)]
            choices=[(i,j) for i in range(n) for j in range(i+1,n) if not(target[i]>=0 and target[i]==target[j])]
        else:
            demands=[rng.randrange(n+1) for _ in range(m)]
            choices=list(itertools.combinations(range(n),2))
        if not choices:continue
        pairs=rng.sample(choices,rng.randrange(1,len(choices)+1))
        d=gracar(agents=n,roles=m,agent_role_caps=caps,exact_role_demands=demands,q_units=[[rng.randrange(10001) for _ in range(m)] for i in range(n)],same_role_conflicts=[dict(agent_a=i,agent_b=j) for i,j in pairs])
        expected=oracle(d);got=run(d)
        assert got.candidate=="GRACAR"
        if expected is None:assert got.status=="infeasible";counts["infeasible"]+=1
        else:assert got.status=="optimal" and got.verified_feasible and got.qualification_sum_units==expected;counts["optimal"]+=1
    d=gracar();got=run(d)
    assert got.qualification_sum_units==20000
    assert not any((0,j) in {(p.agent_index,p.role_index) for p in got.assignments} and (1,j) in {(p.agent_index,p.role_index) for p in got.assignments} for j in range(2))
    assert run(gracar(same_role_conflicts=[dict(agent_a=i,agent_b=j) for i,j in itertools.combinations(range(4),2)])).status=="infeasible"
    assert assess(gracar(same_role_conflicts=None)).status=="needs_information"
    assert assess(gracar(same_role_conflicts=[])).candidate=="GRA"
    for pairs in ([dict(agent_a=0,agent_b=0)],[dict(agent_a=2,agent_b=1)],[dict(agent_a=0,agent_b=4)],[dict(agent_a=0,agent_b=1)]*2):
        assert assess(gracar(same_role_conflicts=pairs)).status=="invalid"
    assert assess(gracar(schema_version="assignment-v1")).status=="invalid"
    assert assess(gracar(agent_role_caps=[2,1,1,1])).status=="unsupported"
    assert assess(gracar(objective="maximize_weighted_qualification",role_weights=[1,2])).status=="unsupported"
    assert assess(gracar(agents=13)).status=="unsupported"
    assert assess(gracar(roles=7)).status=="unsupported"
    assert assess(gracar(other_constraints="present")).status=="unsupported"
    assert assess(gracar(data_basis="real_or_uncertain")).status=="unsupported"
    # Check unchanged old digest exactly, not merely equal objective.
    v1=base();v1_values=v1.model_dump(mode="json");v1_values.pop("same_role_conflicts")
    assert digest(v1)==hashlib.sha256(json.dumps(v1_values,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    assert run(v1).qualification_sum_units==15000
    assert solve(gracar(same_role_conflicts=[dict(agent_a=1,agent_b=2)]),Confirmation(input_digest=digest(d),user_confirmed=True)).status=="confirmation_required"
    worst=gracar(agents=12,roles=6,agent_role_caps=[1]*12,exact_role_demands=[2]*6,q_units=[[rng.randrange(10001) for _ in range(6)] for _ in range(12)],same_role_conflicts=[dict(agent_a=0,agent_b=1)])
    t=time.perf_counter();result=run(worst);elapsed=(time.perf_counter()-t)*1000
    assert result.status=="optimal" and len(result.assignments)==12
    print(json.dumps({"exhaustive_cases":sum(counts.values()),"outcomes":counts,"max_bound_ms":round(elapsed,2),"real_data":False,"external_transfer":False}))
if __name__=="__main__":main()
