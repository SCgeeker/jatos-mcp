# Official JATOS example studies

Unmodified copies of example studies published by the JATOS project at
<https://github.com/JATOS/JATOS_examples> (`examples/` on `main`, downloaded 2026-12-14),
listed on jatos.org "Example Studies". The JATOS_examples repository is licensed under the
[Apache License 2.0](http://www.apache.org/licenses/LICENSE-2.0.html); third-party libraries
inside the archives (jQuery, jsPsych, SurveyJS, Bootstrap, 2048) keep their own MIT licences.

They are the acceptance inputs of `build_jatos_study` and `check_jatos_study`
(openspec: add-jatos-study-toolset, tasks 4.4 and 5.2): each must check with zero errors and
survive unpack -> build -> unpack unchanged except for the build identifier.

| File | Why it is here | SHA-256 |
|---|---|---|
| `hello_world.jzip` | 5 components, plain jatos.js calls | `59a12d15db7ff08558d740146b41175d1bc5440287ea8f6b4a6cb36d8bb1b2d3` |
| `jspsych_7_simple_reaction_time_task.jzip` | jsPsych 7 | `372b8a7d45ca0af0bc3736270e8fd935699c20891589943201e1f1d82a6d1d4d` |
| `survey.js_ui_example.jzip` | SurveyJS questionnaire, 4 components | `6c93eccdd0c9c7b1d8a43afed72eb130ba80b61a1cf4c2063b478a9284c3883a` |
| `2048.jzip` | game; also carries `.DS_Store` and `*~` files that must be kept | `8f5129104fdbbd1ddb25a7b3ee640f6fa16420e6271938b7ed9fcff9696cdf70` |
| `drawing_and_upload.jzip` | 2 components, `uploadResultFile` | `ea3eef54c055ef90448976656cbe43bcf5d4c203803f515fc396d92b12692c3b` |
| `group_chat.jzip` | `groupStudy: true` | `ce42278954626049842c650b60f91dd40c63a303cb33b5506203a9c24cd2f235` |

`potato_compass.jzip` (sha256 `8bf0af44340abfc89838c929b23d73230312018eacd43b30bd76e187565cf08d`) is the test study of the JATOS source tree
(`test/resources/potato_compass.jzip`, Apache-2.0), copied here so the tests do not depend on where this
directory is checked out.

To run the same checks over every official example, download them into a directory and set
`JATOS_EXAMPLES_DIR` to it; `tests/test_build_check_examples.py` then covers each `.jzip` found
there (skipped otherwise).
