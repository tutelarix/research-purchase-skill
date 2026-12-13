"""Resolve one product field without converting uncertainty into a value."""
from decimal import Decimal, InvalidOperation
from exchange import current_observations

# Deliberately small conversion registry; unknown dimensions remain unresolved.
UNITS = {'g': ('mass', Decimal(1)), 'kg': ('mass', Decimal(1000)),
         'mm': ('length', Decimal(1)), 'cm': ('length', Decimal(10)), 'm': ('length', Decimal(1000))}

def _known_load(value):
    return type(value) in (int, float, Decimal) and Decimal(str(value)).is_finite()


def resolve_field(observations: list, requirement: dict) -> dict:
    """requirement: unit, conditions, variant, minimum/maximum, load_required/load/load_unit.

    Input observations belong to ONE product/field. Values are already extracted
    from quoted evidence; this function never infers a number from prose.
    related_version observations are supporting evidence only. Return evidence
    IDs plus separate unresolved evidence, preserving every supplied observation.
    """
    accepted, pending, values, conditions, loads, units = [], [], [], [], [], []
    result = {'status':'unknown', 'value':None, 'unit':requirement.get('unit'),
              'meets':None, 'evidence':accepted, 'unresolved':pending, 'observations':observations}
    requested_load = requirement.get('load')
    if (requirement.get('load_required') or 'load' in requirement) and not _known_load(requested_load):
        return dict(result, reason='Buyer load is required')
    disputed = False
    for observation in current_observations(observations):
        reason = None
        if any(key in requirement and observation.get(key) != requirement[key]
               for key in ('product_id', 'field')):
            reason = 'Different product or field'
        elif (observation.get('identity_confirmed') is False
              or observation.get('exact_variant') is False
              or observation.get('identity') not in (None, 'confirmed')
              or observation.get('related_version')
              or ('variant' in observation and (not isinstance(observation['variant'], str)
                  or not observation['variant'].strip()
                  or observation['variant'].strip().lower() in ('unknown', 'unconfirmed')))
              or (requirement.get('variant') and observation.get('variant') != requirement['variant'])):
            reason = 'Related or unconfirmed variant'
        elif requirement.get('conditions') and observation.get('conditions') != requirement['conditions']:
            reason = 'Different or unknown measurement conditions'
        elif 'load_unit' in requirement and observation.get('load_unit') != requirement['load_unit']:
            reason = 'Different or unknown buyer load unit'
        elif requested_load is not None and (
                not _known_load(observation.get('load'))
                or observation['load'] != requested_load
                or ('load_unit' in requirement and observation.get('load_unit') != requirement['load_unit'])):
            reason = 'Different or unknown buyer load'
        elif observation.get('status') != 'verified':
            reason = observation.get('status', 'unchecked')
            disputed |= reason == 'conflicting'
        elif 'value' not in observation or observation['value'] is None:
            reason = 'Missing value'
        value = observation.get('value')
        unit = observation.get('unit')
        target = requirement.get('unit') if requirement.get('unit') is not None else unit
        quantitative = target in UNITS or unit in UNITS or any(k in requirement for k in ('minimum', 'maximum'))
        if reason is None and (quantitative or type(value) in (int, float, Decimal)):
            try:
                if type(value) not in (int, float) or not Decimal(str(value)).is_finite():
                    reason = 'Invalid numeric value'
            except (InvalidOperation, ValueError):
                reason = 'Invalid numeric value'
        if reason is None and type(value) in (int, float):
            value = Decimal(str(value))
        if reason is None and target != unit:
            if unit in UNITS and target in UNITS and UNITS[unit][0] == UNITS[target][0]:
                try: value = value * UNITS[unit][1] / UNITS[target][1]
                except (InvalidOperation, ValueError, OverflowError): reason = 'Invalid numeric value'
            else:
                reason = 'Disputed or incompatible unit'; disputed = True
        if reason is None and quantitative and (not value.is_finite() or not Decimal(str(float(value))).is_finite()):
            reason = 'Invalid numeric value'
        if reason:
            pending.append({'id':observation.get('id'), 'reason':reason})
        else:
            values.append(value); conditions.append(observation.get('conditions')); accepted.append(observation.get('id'))
            loads.append((observation.get('load'), observation.get('load_unit')))
            units.append(target)
    if requirement.get('unit') is None and units:
        distinct_units = set(units)
        if len(distinct_units) == 1:
            result['unit'] = units[0]
        elif all(unit in UNITS for unit in units) and len({UNITS[unit][0] for unit in units}) == 1:
            # Use a stable base unit when compatible sources supply several units.
            target = min(distinct_units, key=lambda unit: (UNITS[unit][1], unit))
            values = [value * UNITS[unit][1] / UNITS[target][1] for value, unit in zip(values, units)]
            result['unit'] = target
            if any(not value.is_finite() or not Decimal(str(float(value))).is_finite() for value in values):
                disputed = True
        else:
            disputed = True
    load_contexts = {(type(load).__name__ if isinstance(load, bool) else None, load, unit) for load, unit in loads}
    if (disputed or len(set(str(c) for c in conditions)) > 1 or len(load_contexts) > 1
            or (values and any(v != values[0] or isinstance(v, bool) != isinstance(values[0], bool)
                               for v in values[1:]))):
        return dict(result, status='conflicting', reason='Evidence requires resolution')
    if not values: return dict(result, reason='No comparable verified observation')
    value = values[0]
    meets = None
    if 'minimum' in requirement or 'maximum' in requirement:
        if isinstance(value, Decimal):
            bounds = [requirement[k] for k in ('minimum', 'maximum') if k in requirement]
            if all(type(bound) in (int, float) and Decimal(str(bound)).is_finite() for bound in bounds):
                meets = (Decimal(str(requirement.get('minimum', '-Infinity'))) <= value
                         <= Decimal(str(requirement.get('maximum', 'Infinity'))))
    return dict(result, status='resolved', value=float(value) if isinstance(value, Decimal) else value,
                meets=meets, reason=None)
