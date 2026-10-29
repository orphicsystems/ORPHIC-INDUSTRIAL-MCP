'use strict';
(() => {
  let activeProgram=null, refreshing=false;
  const workspace=()=>state.platform||{programs:[],domains:[],counts:{}};
  const programs=()=>workspace().programs||[];
  const current=()=>programs().find(p=>p.id===activeProgram)||programs().filter(p=>!p.superseded_by).at(-1)||programs().at(-1);
  const terminal=status=>['succeeded','failed','interrupted','cancelled'].includes(status);
  const tone=status=>['failed','blocked','rejected','interrupted'].includes(status)?'amber':'gray';
  const idLabel=id=>byId(id)?.payload.name||byId(id)?.payload.title||id;

  function programsView(){
    const counts=workspace().counts||{};
    return heading('POLYFORGE / COMPUTATIONAL PLATFORM','Computational programs',
      'Connect material research, supply constraints and process evidence in one traceable run.',
      '<button class="button" data-program-demo>Load unified example</button><button class="button primary" data-new-program>＋ New program</button>')+
      `<div class="stats">${[['Active programs',counts.active_programs||0,'Immutable revisions'],['Computational engines',counts.domains||0,'Shared operation contracts'],['Registered operations',counts.operations||0,'One worker runtime'],['Program attempts',counts.program_runs||0,'Retained execution history']].map(([label,value,note])=>`<div class="stat"><span class="stat-label">${esc(label)}</span><div class="stat-value">${value}</div><div class="stat-note">${esc(note)}</div></div>`).join('')}</div>`+
      `<div id="program-selector">${programSelector()}</div><div id="program-detail" aria-live="polite">${programDetail()}</div>`+
      panel('Computational engine directory','The operation registry is shared by the browser, CLI, MCP and Bevy runner.',
        `<div class="panel-content program-domains">${(workspace().domains||[]).map(d=>`<details><summary><strong>${esc(d.name)}</strong> <span class="caption">${d.operations.length} operations</span></summary><p class="note">${esc(d.description)}</p><div class="toolbar">${d.operations.map(op=>op==='apply_machine_change'?`<span class="badge gray">${esc(human(op))} · unavailable writes</span>`:`<button class="text-button" data-program-operation="${esc(op)}">${esc(human(op))} →</button>`).join('')}</div></details>`).join('')}</div>`);
  }

  function programSelector(){
    if(!programs().length)return '';
    const selected=current();activeProgram=selected.id;
    return `<label>Retained program revision<select id="active-program">${programs().map(p=>option(p.id,p.name+(p.superseded_by?' · superseded':''),p.id===selected.id)).join('')}</select></label>`;
  }

  function programDetail(){
    const program=current();
    if(!program)return empty('Bring the computation together','Create a program from an existing research specification, or load the synthetic example to follow one connected run.','<button class="button primary" data-program-demo>Load unified example</button>');
    const run=program.latest_run, active=run&&!terminal(run.status), ready=Boolean(program.workflow_plan_id);
    return `<div class="engine-banner"><div><p class="eyebrow">${esc(program.nature)} · PROGRAM REVISION</p><h2>${esc(program.name)}</h2><p>${esc(program.objective)}</p></div>${badge(program.status,tone(program.status))}</div>`+
      `<div class="toolbar program-actions"><button class="button" data-compile-program="${esc(program.id)}">Compile program</button>${ready&&!active?`<button class="button primary" data-run-program="${esc(program.workflow_plan_id)}">Run program</button>`:''}${active?`<button class="button" data-stop-program="${esc(run.id)}">Request cancellation</button>`:''}<button class="text-button" data-revise-program="${esc(program.id)}">Create revision →</button><button class="text-button" data-inspect="${esc(program.id)}">Frozen source →</button>${program.compilation_id?`<button class="text-button" data-inspect="${esc(program.compilation_id)}">Compilation →</button>`:''}</div>`+
      (program.diagnostics?.length?`<div class="inline-error" role="alert">${program.diagnostics.map(d=>`<p>${esc(d.stage||'Program')}: ${esc(d.message||JSON.stringify(d))}</p>`).join('')}</div>`:'')+
      `<div class="columns"><div>${panel('Computation stages','Dependencies order execution. Explicit bindings transfer retained outputs.',`<div class="table-wrap"><table class="program-stages"><thead><tr><th>Stage / dependencies</th><th>Outcome</th><th>Retained evidence</th></tr></thead><tbody>${program.stages.map(s=>`<tr data-program-stage="${esc(s.id)}"><td><strong>${esc(s.name)}</strong><p class="caption">${esc(human(s.kind))} · ${s.depends_on.length?'after '+esc(s.depends_on.join(', ')):'independent input'}</p></td><td>${badge(s.status,tone(s.status))}</td><td>${s.output_record_id?`<button class="text-button" data-inspect="${esc(s.output_record_id)}">Calculation →</button>`:'<span class="caption">Awaiting output</span>'}${s.check_record_id?`<br><button class="text-button" data-inspect="${esc(s.check_record_id)}">Result check →</button>`:''}</td></tr>`).join('')}</tbody></table></div>`)}${panel('Run history','Attempts retain their own frozen plan, jobs and result checks.',program.runs?.length?`<div class="panel-content">${program.runs.slice().reverse().map(r=>`<div class="activity"><div><strong>${esc(r.status)}</strong><p class="caption">${esc(r.id)}</p></div>${r.latest_event_id?`<button class="text-button" data-inspect="${esc(r.latest_event_id)}">Attempt evidence →</button>`:''}${terminal(r.status)&&r.latest_event_id?`<button class="button small" data-export-program="${esc(r.latest_event_id)}">Export run evidence</button>`:''}</div>`).join('')}</div>`:empty('No execution attempt yet','Compile the source, inspect its diagnostics, then run the frozen plan.'))}</div><div>${panel('Material identity scope','Every material remains a separate canonical identity.',`<div class="panel-content">${program.material_ids.map(id=>`<p><button class="text-button" data-inspect="${esc(id)}">${esc(idLabel(id))} →</button></p>`).join('')}<p class="note">A program can compare different exact material domains. It does not establish that a discovered candidate was manufactured in a reference process.</p></div>`)}${panel('Result meaning','Execution and application qualification are separate.',`<div class="panel-content"><p class="scientific-prose">Each stage keeps its calculation and acceptance check. A rejected check stops dependent work and remains inspectable.</p><p class="note">Program completion does not grant production release, material substitution or machine commands. Evidence origin and application qualification remain explicit.</p></div>`)}</div></div>`;
  }

  function refreshProgramPanels(){
    if(view!=='programs')return;
    const selector=$('#program-selector'), detail=$('#program-detail');
    if(selector&&!selector.contains(document.activeElement))selector.innerHTML=programSelector();
    if(detail){const html=programDetail();if(detail.innerHTML!==html)detail.innerHTML=html;}
    bindPrograms();bindInspectors(detail||document);
  }

  function newProgram(identity=null){
    const old=identity?byId(identity):null, spec=latest('discovery_spec');
    const payload=old?.payload||{};
    const materialIds=new Set(payload.material_ids||[]);
    if(!old&&spec){
      for(const key of [...spec.payload.training_definition_ids,...spec.payload.candidate_definition_ids]){
        const definition=byId(key)?.payload;if(!definition)continue;
        materialIds.add(definition.material_id);
        const formula=byId(definition.formulation_id)?.payload.formulation;
        for(const ingredient of formula?.ingredients||[]){const grade=byId(ingredient.grade_id);if(grade)materialIds.add(grade.payload.material_id);}
      }
    }
    const sourceIds=payload.source_ids||spec?.payload.source_ids||[];
    const stages=payload.stages||(spec?[{id:'research',name:'Material research',kind:'material_research',spec_id:spec.id}]:[{id:'accounting',name:'Formulation accounting',kind:'operation',operation:'validate_formulation',input:{basis:'mass_as_supplied',ingredients:[{id:'resin',role:'resin',amount:100}]},criteria:[{path:['status'],equals:'valid'}]}]);
    const boxes=(kind,name,chosen)=>(kind==='source'?[...records('source'),...records('evidence_artifact')]:records(kind)).map(r=>`<label class="check-row"><input type="checkbox" name="${name}" value="${esc(r.id)}" ${chosen.includes(r.id)?'checked':''}><span>${esc(r.payload.name||r.payload.title||r.payload.filename||r.id)}</span></label>`).join('');
    openEditor(old?'Create an immutable program revision':'Create a computational program',
      `<label>Program name<input name="name" required value="${esc(payload.name||'Material development study')}"></label><label>Research objective<textarea name="objective" required>${esc(payload.objective||'Define the material question, evidence and intended computational outcomes.')}</textarea></label><p class="section-label">MATERIAL IDENTITIES · SELECT THE DECLARED SCOPE</p><div class="selection-list">${boxes('material','material_ids',[...materialIds])||'<p class="note">Retain a material identity first, or load the unified example.</p>'}</div><p class="section-label">SOURCE EVIDENCE</p><div class="selection-list">${boxes('source','source_ids',sourceIds)}</div>${jsonField('Stages · operation inputs, dependencies, bindings and result criteria','stages',stages)}${old?'<label>Revision actor<input name="actor" required></label><label>Reason for this revision<textarea name="reason" required></textarea></label>':''}<p class="note">Saving retains a draft. Compilation resolves the graph; running executes calculations through the existing workers.</p>`,
      async f=>{
        const data={name:f.get('name'),objective:f.get('objective'),material_ids:f.getAll('material_ids'),source_ids:f.getAll('source_ids'),stages:JSON.parse(f.get('stages')),purpose:payload.purpose||'research',evidence_ids:payload.evidence_ids||[]};
        if(old)Object.assign(data,{supersedes:old.id,revision_actor:f.get('actor'),revision_reason:f.get('reason')});
        const record=await api('records',{kind:'computational_program',data});activeProgram=record.id;return record;
      });
  }

  function bindPrograms(scope=document){
    const all=(selector,handler)=>scope.querySelectorAll(selector).forEach(button=>button.onclick=()=>Promise.resolve().then(()=>handler(button)).catch(error=>toast(error.message)));
    all('[data-new-program]',()=>newProgram());all('[data-revise-program]',b=>newProgram(b.dataset.reviseProgram));
    all('[data-program-demo]',async b=>{b.disabled=true;try{const result=await api('platform/demo',{});activeProgram=result.program_id;await refresh();toast('Synthetic computational program retained');}finally{b.disabled=false;}});
    all('[data-compile-program]',async b=>{b.disabled=true;try{await submitJob('compile_computational_program',{program_id:b.dataset.compileProgram});}finally{b.disabled=false;}});
    all('[data-run-program]',async b=>{b.disabled=true;try{await api('workflows',{plan_id:b.dataset.runProgram});await refresh();toast('Program execution started');}finally{b.disabled=false;}});
    all('[data-stop-program]',async b=>{await api('workflows/'+encodeURIComponent(b.dataset.stopProgram)+'/cancel',{});await refresh();toast('Cancellation request retained');});
    all('[data-export-program]',b=>submitJob('export_material_package',{record_id:b.dataset.exportProgram,requested_use:byId(current()?.id)?.payload.purpose||'research'}));
    all('[data-program-operation]',b=>{openJobEditor();const select=$('#editor-fields [name=operation]');select.value=b.dataset.programOperation;select.dispatchEvent(new Event('change'));});
    const selector=$('#active-program');if(selector)selector.onchange=()=>{activeProgram=selector.value;refreshProgramPanels();};
  }

  const previousBind=window.MaterialPlatform.bind, previousRefresh=window.MaterialPlatform.refresh;
  window.MaterialPlatform.views.programs=programsView;
  window.MaterialPlatform.bind=scope=>{previousBind(scope);bindPrograms(scope);};
  window.MaterialPlatform.refresh=()=>{previousRefresh();refreshProgramPanels();};
  titles.programs='Computational programs';
  setInterval(async()=>{
    if(view!=='programs'||document.hidden||refreshing)return;
    refreshing=true;
    try{state=await api('state');refreshProgramPanels();}catch(error){/* Keep retained results and editor drafts visible while reconnecting. */}
    finally{refreshing=false;}
  },2500);
})();
