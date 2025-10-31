# Contributing to Py_File_Orgnizer

Thank you for your interest in contributing to Py_File_Orgnizer! Here's how to contribute:

## Branch Workflow

1. **Never** push directly to the `master` branch
2. Create a new feature branch for your work:
   ```bash
   git checkout master
   git pull origin master
   git checkout -b feature/your-feature-name
   ```

3. Make your changes in the feature branch
4. Commit your changes with clear messages:
   ```bash
   git add .
   git commit -m "feat: describe your feature"
   ```

5. Push your branch:
   ```bash
   git push -u origin feature/your-feature-name
   ```

6. Create a Pull Request (PR) on GitHub

## Pull Request Guidelines

1. Create PR from your feature branch to `master`
2. Describe your changes in detail
3. Reference any related issues
4. Wait for code review
5. Address review comments if any
6. PR will be merged after approval

## Commit Message Format

Use semantic commit messages:
- `feat:` for new features
- `fix:` for bug fixes
- `docs:` for documentation
- `style:` for formatting
- `refactor:` for code restructuring
- `test:` for adding tests
- `chore:` for maintenance

## Code Style

- Follow PEP 8 guidelines
- Add docstrings to functions and classes
- Comment complex logic
- Keep functions focused and small

## Testing

- Add tests for new features
- Ensure all tests pass before PR
- Update documentation if needed

## Questions?

Open an issue for:
- Bug reports
- Feature requests
- General questions

Thank you for contributing!