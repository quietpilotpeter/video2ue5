"""Trusted UE editor entry point launched by render_mrq.py. No map or package saves."""
from pathlib import Path
import json
import os
import traceback
import unreal as ue

request=json.loads(Path(os.environ['V2U_JOB']).read_text(encoding='utf8'))
out=Path(request['out'])
errors=[]
queue=executor=pipeline=handle=None
running=ending=False
last=-1
ticks=0
log=ue.log


def set_values(obj,**kw):
    for name,value in kw.items():
        obj.set_editor_property(name,value)
    return obj


def check(ok,what):
    if not ok:
        raise RuntimeError(what)


def record_error(message):
    errors.append(str(message))
    with (out/'exception.txt').open('a',encoding='utf8') as f:
        f.write(str(message)+'\n')
    ue.log_error(str(message))


def trouble(executor,pipe,fatal,message):
    record_error(message)


def finished(executor,success):
    global ending
    result=dict(success=bool(success),errors=errors,engine=ue.SystemLibrary.get_engine_version(),last_index=last)
    (out/'complete.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    ending=True


def watch():
    global pipeline,last
    if last>=request["stop"]-request["start"]-1:return
    lib=ue.MoviePipelineLibrary
    if pipeline is None:
        live=[p for p in ue.ObjectIterator(ue.MoviePipeline)
              if lib.get_pipeline_state(p)==ue.MovieRenderPipelineState.PRODUCING_FRAMES
              and str(lib.get_job_name(p))=='OpenShot']
        if not live:return
        check(len(live)==1,'Ambiguous render pipeline')
        pipeline=live[0]
    if lib.get_pipeline_state(pipeline)!=ue.MovieRenderPipelineState.PRODUCING_FRAMES:
        pipeline=None
        return
    shot=lib.get_current_executor_shot(pipeline)
    if not shot or lib.get_current_segment_state(pipeline)!=ue.MovieRenderShotState.RENDERING:return
    frame=lib.get_current_segment_work_metrics(pipeline).output_frame_index
    if frame==last:return
    cfg=pipeline.get_pipeline_primary_config()
    sampler=lib.find_or_get_default_setting_for_shot(ue.MoviePipelineAntiAliasingSetting,cfg,shot)
    size=lib.get_effective_output_resolution(cfg,shot)
    aa={n:sampler.get_editor_property(n) for n in ('override_anti_aliasing','spatial_sample_count',
          'temporal_sample_count','render_warm_up_count','engine_warm_up_count','render_warm_up_frames')}
    aa['anti_aliasing_method']=str(sampler.get_editor_property('anti_aliasing_method'))
    row=dict(index=frame,size=[size.x,size.y],aa=aa,
             cvars={n:ue.SystemLibrary.get_console_variable_string_value(n) for n in request['inspect']})
    with (out/'runtime.jsonl').open('a',encoding='utf8') as f:
        f.write(json.dumps(row)+'\n')
    last=frame


def render():
    global queue,executor
    project=Path(ue.Paths.convert_relative_path_to_full(ue.Paths.get_project_file_path())).resolve()
    check(project==Path(request['project']).resolve(),'Wrong project')
    world=ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_editor_world()
    check(world.get_path_name().split('.')[0]=='/Game/Take/L_Scene','Check editor startup map')
    seq=ue.EditorAssetLibrary.load_asset('/Game/Take/LS_Shot')
    check(seq and seq.get_playback_end()==request['count'] and
          seq.find_tracks_by_type(ue.MovieSceneCameraCutTrack),'Sequence mismatch')
    check(seq.get_display_rate().numerator==request['fps']*seq.get_display_rate().denominator,'Frame rate mismatch')
    ue.AutomationLibrary.finish_loading_before_screenshot()
    queue=ue.MoviePipelineQueue()
    job=queue.allocate_new_job(ue.MoviePipelineExecutorJob)
    set_values(job,job_name='OpenShot',map=ue.SoftObjectPath(world.get_path_name()),
               sequence=ue.SoftObjectPath(seq.get_path_name()))
    add=job.get_configuration().find_or_add_setting_by_class
    partial=request['start']!=0 or request['stop']!=request['count']
    settings=set_values(add(ue.MoviePipelineOutputSetting),output_resolution=ue.IntPoint(*request['size']),
                  output_directory=ue.DirectoryPath((out/'ue').as_posix()),file_name_format='{frame_number}',
                  zero_pad_frame_numbers=4,override_existing_output=False,flush_disk_writes_per_shot=True,
                  use_custom_frame_rate=False,use_custom_playback_range=partial)
    if partial:
        set_values(settings,custom_start_frame=request['start'],custom_end_frame=request['stop'])
    add(ue.MoviePipelineDeferredPassBase)
    add(ue.MoviePipelineImageSequenceOutput_PNG)
    set_values(add(ue.MoviePipelineGameOverrideSetting),cinematic_quality_settings=True,use_lod_zero=True,
               disable_hlo_ds=True,use_high_quality_shadows=True,
               texture_streaming=ue.MoviePipelineTextureStreamingMethod.FULLY_LOAD)
    set_values(add(ue.MoviePipelineAntiAliasingSetting),override_anti_aliasing=True,
               anti_aliasing_method=ue.AntiAliasingMethod.AAM_TEMPORAL_AA,spatial_sample_count=1,
               temporal_sample_count=1,render_warm_up_count=request['warmup'],render_warm_up_frames=True,
               engine_warm_up_count=8,use_camera_cut_for_warm_up=False)
    console=add(ue.MoviePipelineConsoleVariableSetting)
    for k,v in {'r.ScreenPercentage':100,'r.MotionBlurQuality':4,'r.Shadow.Virtual.MaxPhysicalPages':5632,
                'r.Shadow.Virtual.ResolutionLodBiasLocal':0,'r.Lumen.ScreenProbeGather.DownsampleFactor':16,
                'r.Lumen.Reflections.DownsampleFactor':1,'r.Lumen.TranslucencyReflections.FrontLayer.Enable':1,
                'r.Lumen.TranslucencyReflections.FrontLayer.Allow':1,'r.Lumen.Reflections.MaxRoughnessToTrace':.56,
                'r.Lumen.Reflections.Temporal.MaxFramesAccumulated':24}.items():
        console.add_or_update_console_variable(k,float(v))
    executor=ue.MoviePipelinePIEExecutor()
    # The editor itself runs -RenderOffscreen. Keep the virtual MRQ viewport registered.
    executor.set_is_rendering_offscreen(False)
    executor.on_executor_errored_delegate.add_callable(trouble)
    executor.on_executor_finished_delegate.add_callable(finished)
    log('OpenShot starting offscreen render')
    executor.execute(queue)


def tick(seconds):
    global running,ticks,ending
    ticks+=1
    if ending:
        ue.unregister_slate_post_tick_callback(handle)
        ue.SystemLibrary.quit_editor()
        return
    try:
        if not running and ticks>=4:
            running=True
            render()
        elif running and not errors:
            watch()
    except Exception:
        record_error(traceback.format_exc())
        if not executor or not executor.is_rendering():
            ending=True


handle=ue.register_slate_post_tick_callback(tick)
log('OpenShot queued')
