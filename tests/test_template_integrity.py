import os
import ast
import pytest

def test_render_template_references():
    """Verify that all template filenames referenced in render_template() calls actually exist on disk."""
    templates_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'templates'))
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    
    missing_templates = []
    checked_calls = 0
    
    # Scan app/ and blueprints/ directories
    for dir_name in ['app', 'blueprints']:
        target_dir = os.path.join(project_root, dir_name)
        if not os.path.exists(target_dir):
            continue
            
        for root, _, files in os.walk(target_dir):
            for file in files:
                if not file.endswith('.py'):
                    continue
                file_path = os.path.join(root, file)
                
                with open(file_path, 'r', encoding='utf-8') as f:
                    try:
                        tree = ast.parse(f.read(), filename=file_path)
                    except SyntaxError:
                        continue
                        
                for node in ast.walk(tree):
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'render_template':
                        if len(node.args) > 0:
                            first_arg = node.args[0]
                            template_name = None
                            if isinstance(first_arg, ast.Constant):
                                if isinstance(first_arg.value, str):
                                    template_name = first_arg.value
                            elif 'Str' in dir(ast):
                                if type(first_arg).__name__ == 'Str':
                                    template_name = getattr(first_arg, 's', None)
                                
                            if isinstance(template_name, str):
                                checked_calls += 1
                                # Verify existence
                                template_path = os.path.join(templates_dir, template_name)
                                if not os.path.exists(template_path):
                                    rel_file = os.path.relpath(file_path, project_root)
                                    missing_templates.append((rel_file, node.lineno, template_name))
                                    
    print(f"\nSuccessfully checked {checked_calls} render_template() calls.")
    if missing_templates:
        error_msg = "\n".join(
            [f"- {file}:{line} references missing template '{tpl}'" for file, line, tpl in missing_templates]
        )
        pytest.fail(f"Found references to missing Jinja2 templates:\n{error_msg}")

def test_template_syntax(app):
    """Compile and load all templates to ensure there are no Jinja2 syntax errors."""
    with app.app_context():
        for template_name in app.jinja_env.list_templates():
            # Skip templates outside our control if any (e.g. from libraries)
            try:
                app.jinja_env.get_template(template_name)
            except Exception as e:
                pytest.fail(f"Jinja2 Template Syntax Error in '{template_name}': {e}")
