(() => {
  const feedback = document.querySelector('#save-feedback');
  const token = document.querySelector('#bulk-form input[name=csrfmiddlewaretoken]').value;
  const report = (message, error=false) => { feedback.textContent=message; feedback.classList.toggle('error',error); };
  async function save(row, field, values) {
    const body = new URLSearchParams({field});
    values.forEach(v=>body.append(field,v));
    const response = await fetch(row.dataset.url,{method:'POST',headers:{'X-CSRFToken':token},body});
    if (!response.ok) {
      let message='Unable to save. Please retry.';
      try { message=(await response.json()).error || message; } catch {}
      throw new Error(message);
    }
    const result=await response.json();
    const annual=row.querySelector('.annual-roi');
    if(annual) annual.textContent=result.annual_roi;
    report('Saved successfully');
  }
  // Keep the table in a readable display mode until a property is edited.
  const displayValues = new Map();
  function renderValue(input, display) {
    display.textContent='';
    if(input.dataset.field==='progress') {
      const meter=document.createElement('progress');
      meter.max=100; meter.value=Number(input.value)||0;
      const label=document.createElement('span'); label.textContent=input.value+'%';
      display.append(meter,label);
    } else {
      display.textContent=input.value || '—';
      display.classList.toggle('empty-value',!input.value);
    }
    display.title=input.value || 'Click to edit';
  }
  document.querySelectorAll('.portfolio-table input[data-field]').forEach(input=>{
    const button=document.createElement('button');
    button.type='button'; button.className='cell-value';
    button.setAttribute('aria-label','Edit '+input.getAttribute('aria-label'));
    input.before(button); input.hidden=true;
    renderValue(input,button); displayValues.set(input,button);
    button.addEventListener('click',()=>{
      button.hidden=true; input.hidden=false; input.focus();
      if(input.type==='text') input.select();
    });
    input.addEventListener('blur',()=>{input.hidden=true;button.hidden=false;renderValue(input,button);});
    input.addEventListener('keydown',event=>{
      if(event.key==='Enter'){event.preventDefault();input.blur();}
      if(event.key==='Escape'){event.preventDefault();input.value=input.dataset.savedValue;input.blur();}
    });
    input.dataset.savedValue=input.value;
  });
  document.querySelectorAll('[data-field]').forEach(input=>{
    let previous=input.value;
    input.addEventListener('change',async()=>{
      input.disabled=true;
      try {
        await save(input.closest('.project-row'),input.dataset.field,[input.value]);
        previous=input.value; input.dataset.savedValue=previous;
        if(input.dataset.field==='status') location.reload();
      } catch(error) { input.value=previous; report(error.message,true); }
      finally { input.disabled=false; if(displayValues.has(input)) renderValue(input,displayValues.get(input)); }
    });
  });
  document.querySelectorAll('[data-save-leads]').forEach(button=>button.addEventListener('click',async()=>{
    button.disabled=true;
    const pop=button.closest('.lead-pop');
    try { await save(button.closest('.project-row'),'leads',[...pop.querySelectorAll('input:checked')].map(i=>i.value)); location.reload(); }
    catch(error) { report(error.message,true); button.disabled=false; }
  }));
  const rows=[...document.querySelectorAll('.row-select')],bulk=document.querySelector('#bulk-form');
  function selection(){
    const count=rows.filter(r=>r.checked).length;
    bulk.hidden=!count;
    document.querySelector('#selection-count').textContent=count+' selected';
    rows.forEach(r=>r.closest('tr').classList.toggle('row-selected',r.checked));
    document.querySelectorAll('.select-group').forEach(g=>{
      const members=[...g.closest('table').querySelectorAll('.row-select')];
      const checked=members.filter(r=>r.checked).length;
      g.checked=members.length>0&&checked===members.length; g.indeterminate=checked>0&&checked<members.length;
    });
  }
  rows.forEach(r=>r.addEventListener('change',selection));
  document.querySelectorAll('.select-group').forEach(g=>g.addEventListener('change',()=>{g.closest('table').querySelectorAll('.row-select').forEach(r=>r.checked=g.checked);selection();}));
  document.querySelector('#clear-selection').addEventListener('click',()=>{rows.forEach(r=>r.checked=false);selection();});
})();
