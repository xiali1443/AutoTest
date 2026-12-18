export interface Page<T> {items:T[];total:number;page:number;page_size:number}
export type RunStatus = 'queued'|'running'|'passed'|'failed'|'cancelled'|'error'
export interface User {id:string;username:string;role:string;display_name?:string}
export interface TestCase {id:string;name:string;module:string;priority:string;preconditions:string;steps:string[];expected:unknown;script_ref:string;description?:string;created_at?:string;updated_at?:string;version?:number}
export interface Device {id:string;name:string;status:'online'|'offline'|'busy';kind:string;last_seen?:string;heartbeat_at?:string;description?:string}
export interface Run {id:string;name:string;device_id:string;case_ids:string[];status:RunStatus;progress:number;total:number;passed:number;failed:number;created_at:string;started_at?:string;finished_at?:string;faults?:string[]}
export interface RunResult {run_id:string;case_id:string;case_name:string;module:string;status:string;expected:unknown;actual:unknown;error_message?:string|null;duration_ms:number;started_at?:string;finished_at?:string;logs?:unknown[]}
export interface RunLog {timestamp:string;level:string;message:string;case_id?:string}
export interface Defect {id:string;title:string;severity:string;status:string;assignee?:string;description?:string;run_id?:string;case_id?:string;created_at?:string;updated_at?:string;retest_run_ids?:string[];resolution_reason?:string|null;resolution_method?:string|null;resolved_by?:string|null;resolved_at?:string|null}
export interface Project {id:string;name:string;description?:string;version?:string;status?:string}
export interface CANFrame {timestamp?:string;id?:string|number;can_id?:string|number;arbitration_id?:string|number;name?:string;data?:string|number[];dlc?:number;direction?:string;signals?:Record<string,unknown>}
export interface Telemetry {
 timestamp:string;device_id:string;simulated:boolean;speed_kph:number;rpm:number;soc_pct:number;voltage_v:number;current_a:number;battery_temp_c:number;
 doors:Record<string,boolean>;windows?:Record<string,boolean|number>;bluetooth_connected:boolean;volume:number;hvac_on:boolean;hvac_temp_c:number;alerts:string[];can_frames:CANFrame[];
 lights_on?:boolean;seatbelt_fastened?:boolean;locked?:boolean;display_on?:boolean
}
export interface Dashboard {total_runs:number;pass_rate:number|null;online_devices:number;open_defects:number;trend:Array<{date:string;passed:number;failed:number;total?:number}>;modules:Array<{module:string;total:number;passed:number;failed:number}>;recent_runs:Run[]}
export interface RunInput {name:string;device_id:string;case_ids:string[];faults?:string[];scheduled_at?:string;timeout_s?:number}
export interface SocketEvent {type:string;timestamp:string;data:unknown;run_id?:string}

export interface ScriptCase {id:string;name:string;module:string;expected?:unknown;description?:string}

export interface Reservation {id:string;device_id:string;user_id:string;starts_at:string;ends_at:string}

export interface ReportSummary {
 run:Run;results:RunResult[];planned:number;executed:number;asserted:number;passed:number;failed:number;cancelled:number;error:number;not_run:number;pass_rate:number|null;completion_rate:number;duration_ms:number;simulated?:boolean;mode?:string
}
export interface CaseSnapshot {id?:string;case_id?:string;name?:string;script_ref:string;version?:number;assertion_revision?:string;assertion_version?:string;expected?:unknown;[key:string]:unknown}
export interface ComparisonItem {case_id:string;left:RunResult|null;right:RunResult|null;left_snapshot?:CaseSnapshot|null;right_snapshot?:CaseSnapshot|null;comparable:boolean;reason?:string|null;change:string;left_status?:string;right_status?:string;conditions_changed?:boolean;left_faults?:string[];right_faults?:string[]}
export interface Comparison {left:Run;right:Run;items:ComparisonItem[];regressions:number;fixed:number;conditions_changed?:boolean;conditions?:{left:{device_id:string;faults:string[]};right:{device_id:string;faults:string[]}}}
export interface RetestCandidate {run_id:string;run_name?:string;created_at?:string;finished_at?:string;result_status?:string;status?:string;reason?:string|null;comparable?:boolean;eligible_for_resolution?:boolean;latest?:boolean;superseded_by?:string|null}
