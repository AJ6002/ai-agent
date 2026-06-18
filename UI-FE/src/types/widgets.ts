export type WidgetType =
  | 'asset_selector'
  | 'multi_asset_selector'
  | 'time_range_selector'
  | 'date_picker'
  | 'tag_selector'
  | 'site_selector'
  | 'unit_selector'
  | 'dropdown'
  | 'radio_group'
  | 'checkbox_group'
  | 'free_text'
  | 'confirmation';

export interface BaseWidget {
  schema_version: '1.0';
  widget_type: WidgetType;
  required?: boolean;
  target_parameter: string; // The key used in the answers payload
}

export interface Option {
  id: string;
  label: string;
  description?: string;
}

export interface AssetSelectorWidget extends BaseWidget {
  widget_type: 'asset_selector';
  multi_select: false;
  options: Option[];
}

export interface MultiAssetSelectorWidget extends BaseWidget {
  widget_type: 'multi_asset_selector';
  multi_select: true;
  options: Option[];
}

export interface TimeRangeSelectorWidget extends BaseWidget {
  widget_type: 'time_range_selector';
  default_preset?: string;
}

export interface DatePickerWidget extends BaseWidget {
  widget_type: 'date_picker';
}

export interface TagSelectorWidget extends BaseWidget {
  widget_type: 'tag_selector';
  options: Option[];
}

export interface SiteSelectorWidget extends BaseWidget {
  widget_type: 'site_selector';
  options: Option[];
}

export interface UnitSelectorWidget extends BaseWidget {
  widget_type: 'unit_selector';
  options: Option[];
}

export interface DropdownWidget extends BaseWidget {
  widget_type: 'dropdown';
  options: Option[];
}

export interface RadioGroupWidget extends BaseWidget {
  widget_type: 'radio_group';
  options: Option[];
}

export interface CheckboxGroupWidget extends BaseWidget {
  widget_type: 'checkbox_group';
  options: Option[];
}

export interface FreeTextWidget extends BaseWidget {
  widget_type: 'free_text';
  placeholder?: string;
}

export interface ConfirmationWidget extends BaseWidget {
  widget_type: 'confirmation';
  message: string;
}

export type AnyWidget =
  | AssetSelectorWidget
  | MultiAssetSelectorWidget
  | TimeRangeSelectorWidget
  | DatePickerWidget
  | TagSelectorWidget
  | SiteSelectorWidget
  | UnitSelectorWidget
  | DropdownWidget
  | RadioGroupWidget
  | CheckboxGroupWidget
  | FreeTextWidget
  | ConfirmationWidget;
