(function(){
  const $=function(id){return document.getElementById(id);};
  let EN=false;
  try{EN=localStorage.getItem('agews_lang')==='en';}catch(_e){}
  const ui=EN?{
    guides:'Guides',tools:'Tools and templates',brochures:'Brochures',refs:'References',training:'Training',publications:'Release log',
    general:'General user',analyst:'Technical analyst',operator:'Operator',coordinator:'Governorate coordinator',field:'Field team',
    multi:'Multi-hazard',drought:'Drought',climate:'Heat, frost and dust',water:'Water and floods',action:'Anticipatory action',data:'Data and methodology',
    open:'Open material',external:'Open original source',count:'materials found',error:'The catalogue could not be loaded.',
    allTypes:'All types',allAudiences:'All audiences',allTopics:'All topics',allLanguages:'All languages',allStatuses:'All document statuses',allDates:'All years',
    published:'Published',underReview:'Under review',archived:'Archived',latestTitle:'Latest additions and updates',latestIntro:'Recently added or reviewed resources.',updated:'Updated',
    ar:'Arabic',en:'English',bilingual:'Bilingual',draft:'Draft / under review',externalStatus:'External reference',
    metaVersion:'Version',metaPublished:'Published',metaUpdated:'Updated',details:'Publication details',author:'Author',publisher:'Publisher',sources:'Sources',rights:'Reuse / licence',back:'Back to IQ-AgEWS',print:'Print this page',
    eyebrow:'KNOWLEDGE · GUIDES · TOOLKIT',heroTitle:'From warning signal to understanding and action',
    heroIntro:'A practical library for understanding the agricultural early warning dashboard, using guides and applying checklists and templates. Current Arabic materials are drafts aligned with the limitations of this prototype.',
    warning:'Use notice: IQ-AgEWS is a prototype. Thresholds and protocols are not officially approved, and alerts are not government decisions or binding instructions. Do not use these materials as a substitute for competent authorities or field verification.',
    search:'Search the library',searchHint:'For example: drought, tasks, data quality…',empty:'No materials match the current search. Try removing a filter.',
    how:'How to use this library',
    note1:'Start with the user guide to understand Today, Governorate, Tasks and Reference. Then read the technical guide on data sources and indicator limitations, and use the Toolkit templates to document verification, field observations and plans. HTML pages are printable; choose Save as PDF in the browser print dialog.',
    note2:'Core guides now have English companion pages. Some specialist materials and Toolkit column headings remain Arabic-first and require further translation and review.',
    note3:'External resources link to their original publishers. Listing a reference does not imply partnership or endorsement; check reuse terms before reproducing materials.',
    footer:'IQ-AgEWS · Knowledge Centre · Content is updated with system releases'
  }:{
    guides:'الأدلة',tools:'الأدوات والنماذج',brochures:'البروشورات',refs:'المراجع',training:'التدريب',publications:'سجل الإصدارات',
    general:'المستخدم العام',analyst:'المحلل الفني',operator:'المشغل',coordinator:'منسق المحافظة',field:'الفريق الميداني',
    multi:'متعدد المخاطر',drought:'الجفاف',climate:'الحر والصقيع والغبار',water:'المياه والفيضانات',action:'العمل الاستباقي',data:'البيانات والمنهجية',
    open:'فتح المادة',external:'فتح المصدر الأصلي',count:'مادة',error:'تعذر تحميل فهرس المكتبة.',
    allTypes:'كل الأنواع',allAudiences:'كل المستخدمين',allTopics:'كل الموضوعات',allLanguages:'كل اللغات',allStatuses:'كل حالات الوثائق',allDates:'كل السنوات',
    published:'منشورة',underReview:'قيد المراجعة',archived:'مؤرشفة',latestTitle:'أحدث الإضافات والتحديثات',latestIntro:'مواد أضيفت أو روجعت في أحدث إصدار من المكتبة.',updated:'آخر تحديث',
    ar:'العربية',en:'الإنجليزية',bilingual:'ثنائية اللغة',draft:'مسودة / قيد المراجعة',externalStatus:'مرجع خارجي',
    metaVersion:'الإصدار',metaPublished:'تاريخ النشر',metaUpdated:'آخر تحديث',details:'بيانات المادة',author:'المؤلف / الجهة المعدّة',publisher:'الناشر',sources:'المصادر',rights:'حقوق الاستخدام والترخيص',back:'العودة إلى المنظومة',print:'طباعة هذه الصفحة',
    eyebrow:'المعرفة · الأدلة · الأدوات',heroTitle:'من الإشارة إلى الفهم والعمل',
    heroIntro:'مكتبة عملية لفهم لوحة الإنذار المبكر الزراعي، وقراءة الأدلة، وتطبيق قوائم التحقق والنماذج. المواد العربية أدناه مسودات عمل مرتبطة بحدود النسخة الحالية من المنظومة.',
    warning:'تنبيه الاستخدام: IQ-AgEWS نموذج أولي. العتبات والبروتوكولات غير معتمدة رسمياً، والتنبيهات ليست قرارات حكومية أو توجيهات ملزمة. لا تستخدم هذه المواد بديلاً عن الجهات المختصة أو التحقق الميداني.',
    search:'ابحث في المكتبة',searchHint:'مثلاً: الجفاف، المهام، جودة البيانات…',empty:'لا توجد مواد تطابق خيارات البحث الحالية. جرّب إزالة أحد المرشحات.',
    how:'كيف تستخدم المكتبة؟',
    note1:'ابدأ بدليل المستخدم لفهم صفحات اليوم والمحافظة والمهام والمرجع. انتقل إلى الدليل الفني لمعرفة مصادر البيانات وحدود المؤشرات، ثم استخدم قوالب الـToolkit لتوثيق التحقق والملاحظات الميدانية وخطط العمل. صفحات HTML قابلة للطباعة، ويمكن اختيار «حفظ بصيغة PDF» من نافذة الطباعة.',
    note2:'تتوفر نسخ إنجليزية مرافقة للأدلة الأساسية. لا تزال بعض المواد التخصصية وعناوين أعمدة الـToolkit بالعربية وتحتاج إلى ترجمة ومراجعة إضافية.',
    note3:'تتضمن المكتبة مراجع خارجية من ناشريها الأصليين. إدراج المرجع لا يمثل شراكة أو اعتماداً؛ يرجى مراجعة شروط الاستخدام قبل إعادة نشر أي مادة.',
    footer:'IQ-AgEWS · مركز المعرفة · المحتوى قابل للتحديث مع إصدارات المنظومة'
  };
  const typeNames={guide:ui.guides,toolkit:ui.tools,brochure:ui.brochures,reference:ui.refs,training:ui.training,publication:ui.publications};
  const audienceNames={general:ui.general,analyst:ui.analyst,operator:ui.operator,coordinator:ui.coordinator,field:ui.field};
  const hazardNames={multi:ui.multi,drought:ui.drought,climate:ui.climate,water:ui.water,action:ui.action,data:ui.data};
  const languageNames={ar:ui.ar,en:ui.en,bilingual:ui.bilingual};
  const statusNames={published:ui.published,draft:ui.draft,under_review:ui.underReview,archived:ui.archived,external_reference:ui.externalStatus};
  const host=$('kb-results'),count=$('kb-count'),empty=$('kb-empty');
  if(!host)return;
  document.querySelectorAll('[data-print]').forEach(function(b){b.addEventListener('click',function(){window.print();});});
  function setText(selector,value){const el=document.querySelector(selector);if(el)el.textContent=value;}
  function applyEnglish(){
    document.documentElement.lang='en';document.documentElement.dir='ltr';
    setText('.kb-brand span','Knowledge, Guides & Toolkit');
    setText('.kb-actions a',ui.back);setText('.kb-actions button',ui.print);
    setText('.kb-eyebrow',ui.eyebrow);setText('.kb-hero h1',ui.heroTitle);
    const hero=document.querySelector('.kb-hero > p:not(.kb-eyebrow):not(.kb-warning)');if(hero)hero.textContent=ui.heroIntro;
    const warning=document.querySelector('.kb-warning');if(warning)warning.textContent=ui.warning;
    setText('label[for="kb-search"]',ui.search);$('kb-search').placeholder=ui.searchHint;
    const labels=document.querySelectorAll('.kb-filters > label');
    const names=['Resource type ','Audience ','Topic ','Language ','Document status ','Publication / update year '];
    labels.forEach(function(label,i){if(label.firstChild&&label.firstChild.nodeType===3)label.firstChild.textContent=names[i]||'';});
    const options={
      'kb-type':[ui.allTypes,ui.guides,ui.tools,ui.brochures,ui.training,ui.publications,ui.refs],
      'kb-audience':[ui.allAudiences,ui.general,ui.analyst,ui.operator,ui.coordinator,ui.field],
      'kb-hazard':[ui.allTopics,ui.multi,ui.drought,ui.climate,ui.water,ui.action,ui.data],
      'kb-language':[ui.allLanguages,ui.ar,ui.en,ui.bilingual],
      'kb-status':[ui.allStatuses,ui.published,ui.draft,ui.underReview,ui.archived,ui.externalStatus],
      'kb-year':[ui.allDates]
    };
    Object.keys(options).forEach(function(id){Array.from($(id).options).forEach(function(option,i){if(options[id][i])option.textContent=options[id][i];});});
    setText('#kb-empty',ui.empty);setText('.kb-note h2',ui.how);setText('.kb-latest h2',ui.latestTitle);setText('.kb-latest > div p',ui.latestIntro);
    const notes=document.querySelectorAll('.kb-note p');if(notes[0])notes[0].textContent=ui.note1;if(notes[1])notes[1].textContent=ui.note2;if(notes[2])notes[2].textContent=ui.note3;
    setText('.kb-footer',ui.footer);document.title='IQ-AgEWS | Knowledge, Guides & Toolkit';
  }
  if(EN)applyEnglish();
  function makeCard(item){
    const article=document.createElement('article');article.className='kb-card';
    const type=document.createElement('span');type.className='kb-tag';type.textContent=typeNames[item.type]||item.type;article.appendChild(type);
    const h=document.createElement('h2');h.textContent=EN?(item.title_en||item.title_ar):item.title_ar;article.appendChild(h);
    const p=document.createElement('p');p.textContent=EN?(item.description_en||'Arabic content. English review/translation is pending.'):item.description_ar;article.appendChild(p);
    const tags=document.createElement('div');tags.className='kb-tags';
    [audienceNames[item.audience],hazardNames[item.hazard],languageNames[item.language],statusNames[item.review_status]].filter(Boolean).forEach(function(value){const s=document.createElement('span');s.className='kb-tag';s.textContent=value;tags.appendChild(s);});article.appendChild(tags);
    const meta=document.createElement('p');meta.className='kb-card-meta';
    const parts=[];
    if(item.version)parts.push(ui.metaVersion+' '+item.version);
    if(item.published_on)parts.push(ui.metaPublished+' '+item.published_on);
    if(item.updated_on)parts.push(ui.metaUpdated+' '+item.updated_on);
    meta.textContent=parts.join(' · ');if(parts.length)article.appendChild(meta);
    const details=document.createElement('details');details.className='kb-card-details';
    const summary=document.createElement('summary');summary.textContent=ui.details;details.appendChild(summary);
    function addDetail(label,value){
      if(!value)return;
      const line=document.createElement('p');line.className='kb-detail-line';
      const strong=document.createElement('strong');strong.textContent=label+': ';line.appendChild(strong);
      const span=document.createElement('span');span.textContent=value;line.appendChild(span);details.appendChild(line);
    }
    addDetail(ui.author,EN?(item.author_en||item.author):item.author);
    addDetail(ui.publisher,EN?(item.publisher_en||item.publisher):item.publisher);
    addDetail(ui.rights,EN?(item.reuse_rights_en||item.reuse_rights):item.reuse_rights);
    const sourceItems=EN?(item.sources_en||item.sources):item.sources;
    if(Array.isArray(sourceItems)&&sourceItems.length){
      const label=document.createElement('p');label.className='kb-detail-label';label.textContent=ui.sources;details.appendChild(label);
      const list=document.createElement('ul');list.className='kb-source-list';
      sourceItems.forEach(function(source){
        const li=document.createElement('li');
        if(source.startsWith('https://')){const link=document.createElement('a');link.href=source;link.textContent=source;link.target='_blank';link.rel='noopener noreferrer';li.appendChild(link);}
        else{li.textContent=source;}
        list.appendChild(li);
      });
      details.appendChild(list);
    }
    article.appendChild(details);
    const a=document.createElement('a');a.textContent=item.url?ui.external:ui.open;a.href=item.url||item.path;
    if(item.url){a.target='_blank';a.rel='noopener noreferrer';}article.appendChild(a);return article;
  }
  function filter(items){
    const q=($('kb-search').value||'').trim().toLowerCase();
    const type=$('kb-type').value,audience=$('kb-audience').value,hazard=$('kb-hazard').value;
    const language=$('kb-language').value,status=$('kb-status').value,year=$('kb-year').value;
    const result=items.filter(function(item){
      const searchable=[item.title_ar,item.title_en,item.description_ar,item.description_en,item.audience,item.hazard,item.publisher,item.author,(item.sources||[]).join(' ')].join(' ').toLowerCase();
      return (!q||searchable.includes(q))&&(type==='all'||item.type===type)&&(audience==='all'||item.audience===audience)&&(hazard==='all'||item.hazard===hazard)&&(language==='all'||item.language===language)&&(status==='all'||item.review_status===status)&&(!year||year==='all'||String(item.published_on||item.reference_date||item.publication_year||item.updated_on||'').slice(0,4)===year);
    });
    host.replaceChildren();result.forEach(function(item){host.appendChild(makeCard(item));});
    count.textContent=result.length+' '+ui.count;empty.hidden=result.length!==0;
  }
  fetch('catalog.json',{cache:'no-store'}).then(function(response){if(!response.ok)throw new Error('HTTP '+response.status);return response.json();}).then(function(data){
    const items=Array.isArray(data.items)?data.items:[];
    const years=Array.from(new Set(items.map(function(item){
      return String(item.published_on||item.reference_date||item.publication_year||item.updated_on||'').slice(0,4);
    }).filter(function(year){return /^\d{4}$/.test(year);}))).sort().reverse();
    const yearSelect=$('kb-year');
    years.forEach(function(year){const option=document.createElement('option');option.value=year;option.textContent=year;yearSelect.appendChild(option);});
    const latest=$('kb-latest-list');
    const latestItems=items.slice().sort(function(a,b){
      const da=String(a.updated_on||a.published_on||a.reference_date||'');
      const db=String(b.updated_on||b.published_on||b.reference_date||'');
      return db.localeCompare(da);
    }).slice(0,5);
    latest.replaceChildren();
    latestItems.forEach(function(item){
      const li=document.createElement('li');
      const link=document.createElement('a');link.href=item.path||item.url||'#';
      link.textContent=EN?(item.title_en||item.title_ar):item.title_ar;
      if(item.url){link.target='_blank';link.rel='noopener noreferrer';}
      li.appendChild(link);
      const stamp=document.createElement('span');stamp.className='kb-latest-date';
      const date=item.updated_on||item.published_on||item.reference_date||'';
      stamp.textContent=date?(ui.updated+' '+date):'';
      li.appendChild(stamp);latest.appendChild(li);
    });
    ['kb-search','kb-type','kb-audience','kb-hazard','kb-language','kb-status','kb-year'].forEach(function(id){
      $(id).addEventListener(id==='kb-search'?'input':'change',function(){filter(items);});
    });
    filter(items);
  }).catch(function(){count.textContent=ui.error;empty.hidden=false;});
})();
