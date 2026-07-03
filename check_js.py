import re

with open('static/script.js', 'r', encoding='utf-8') as f:
    content = f.read()

# Check for unescaped characters in strings
lines = content.split('\n')
issues = []

for i, line in enumerate(lines):
    # Check for common issues
    if line.count('"') % 2 != 0 and line.count("'") % 2 != 0:
        pass
    
    # Simple check for unclosed brackets
    if line.count('(') != line.count(')'):
        issues.append(f'Line {i+1}: Parentheses mismatch')
    if line.count('{') != line.count('}'):
        issues.append(f'Line {i+1}: Braces mismatch')
    if line.count('[') != line.count(']'):
        issues.append(f'Line {i+1}: Brackets mismatch')

if issues:
    print('Found potential issues:')
    for issue in issues[:20]:
        print(f'  {issue}')
else:
    print('No obvious line-level issues found')

# Check if key functions are defined
functions = ['handleDataFileSelect', 'initTwinSliders', 'updateTotalRatio']
for func in functions:
    if f'function {func}' in content:
        print(f'{func} is defined')
    else:
        print(f'{func} is NOT defined')

# Check TwinSystem
if 'const TwinSystem' in content:
    print('TwinSystem is defined')
else:
    print('TwinSystem is NOT defined')
